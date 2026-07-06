"""Game product exports v1.

This module is part of the deterministic GAME product pipeline.

Primary entrypoint: export_game_product_artifacts_v1(repo_root, workdir)

Key properties required by tests:
- Writes artifacts into <repo_root>/game/out/
- Append-only export of tick_events.jsonl from <workdir>/events.jsonl using an offset file
- Deterministic JSON serialization (sort_keys, stable separators)
- Deterministic audit logging of export errors into <workdir>/ops/game_export_errors.jsonl
- Lock guard for append-only operations using <workdir>/ops/game_out_export.lock

No broad-except is allowed in this repository's locked scopes.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Tuple


def canonical_dumps(obj: Any) -> str:
    """Deterministic JSON dump used for artifacts and audit lines."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _ops_dir(workdir: Path) -> Path:
    return workdir / "ops"


def _audit_path(workdir: Path) -> Path:
    return _ops_dir(workdir) / "game_export_errors.jsonl"


def _offsets_path(workdir: Path) -> Path:
    return _ops_dir(workdir) / "game_out_offsets.json"


def _lock_path(workdir: Path) -> Path:
    return _ops_dir(workdir) / "game_out_export.lock"


def _append_audit(workdir: Path, *, code: str, error: str, artifact: str, tick: int) -> None:
    """Best-effort append of a deterministic audit error entry.

    Constraints from tests:
    - JSONL file exists at workdir/ops/game_export_errors.jsonl
    - Entry must contain only: code, error, artifact, tick (no time/uuid/id)
    - Append-only
    """
    entry = {"code": code, "error": error, "artifact": artifact, "tick": int(tick)}
    path = _audit_path(workdir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(canonical_dumps(entry) + "\n")
    except (OSError, UnicodeEncodeError, UnicodeDecodeError, ValueError, TypeError):
        # Audit must never crash the exporter.
        return


def _read_json(path: Path) -> Tuple[Any, str]:
    """Read JSON file and return (parsed, raw_text)."""
    raw = path.read_text(encoding="utf-8")
    return json.loads(raw), raw


def _safe_read_world_tick(workdir: Path) -> int:
    world_path = workdir / "world.json"
    try:
        if not world_path.exists():
            return 0
        obj, _raw = _read_json(world_path)
        if isinstance(obj, dict):
            return int(obj.get("tick", 0) or 0)
        return 0
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return 0


def _acquire_lock(workdir: Path) -> bool:
    """Acquire append-only export lock.

    Returns True if acquired, False if lock already exists.
    """
    lock = _lock_path(workdir)
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, b"1")
        finally:
            os.close(fd)
        return True
    except FileExistsError:
        return False
    except OSError:
        # Treat unexpected OS errors as "cannot acquire".
        return False


def _release_lock(workdir: Path) -> None:
    lock = _lock_path(workdir)
    try:
        if lock.exists():
            lock.unlink()
    except OSError:
        return


def _load_offsets(workdir: Path) -> Dict[str, int]:
    path = _offsets_path(workdir)
    if not path.exists():
        return {"events_last_line": 0}
    try:
        obj, _raw = _read_json(path)
        if isinstance(obj, dict):
            v = obj.get("events_last_line", 0)
            return {"events_last_line": int(v or 0)}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return {"events_last_line": 0}
    return {"events_last_line": 0}


def _save_offsets(workdir: Path, offsets: Dict[str, int]) -> None:
    path = _offsets_path(workdir)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Deterministic write
    path.write_text(canonical_dumps({"events_last_line": int(offsets.get("events_last_line", 0))}) + "\n", encoding="utf-8")


def _ensure_out_dir(repo_root: Path) -> Path:
    out_dir = repo_root / "game" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _write_json_file(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")


def _export_tick_snapshot(out_dir: Path, *, tick: int, world_raw: str, players_obj: Any, villages_obj: Any, events_lines: int) -> None:
    players_count = len(players_obj) if isinstance(players_obj, dict) else 0
    villages_count = len(villages_obj) if isinstance(villages_obj, dict) else 0
    world_hash = _sha256_bytes(world_raw.encode("utf-8"))
    payload = {
        "schema": "tick_snapshot_v1",
        "tick": int(tick),
        "counts": {"players": int(players_count), "villages": int(villages_count), "events_lines": int(events_lines)},
        "world_hash": world_hash,
    }
    _write_json_file(out_dir / "tick_snapshot.json", payload)


def _export_economy_snapshot(out_dir: Path, *, tick: int, villages_obj: Any) -> None:
    sum_resources: Dict[str, int] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    villages_count = 0
    if isinstance(villages_obj, dict):
        villages_count = len(villages_obj)
        for _vid, v in villages_obj.items():
            if not isinstance(v, dict):
                continue
            res = v.get("resources")
            if not isinstance(res, dict):
                continue
            for k in ("wood", "clay", "iron", "food"):
                val = res.get(k, 0)
                try:
                    sum_resources[k] += int(val or 0)
                except (ValueError, TypeError):
                    # Treat invalid value as 0 without swallowing control-flow.
                    sum_resources[k] += 0
    payload = {
        "schema": "economy_snapshot_v1",
        "tick": int(tick),
        "villages_count": int(villages_count),
        "sum_resources": {k: int(sum_resources[k]) for k in sorted(sum_resources.keys())},
    }
    _write_json_file(out_dir / "economy_snapshot.json", payload)


def _export_season(out_dir: Path, *, world_obj: Any) -> None:
    tick = 0
    if isinstance(world_obj, dict):
        try:
            tick = int(world_obj.get("tick", 0) or 0)
        except (ValueError, TypeError):
            tick = 0
    payload = {
        "schema": "season_export_v1",
        "tick": int(tick),
        "season_id": world_obj.get("season_id") if isinstance(world_obj, dict) else None,
        "season_tick": world_obj.get("season_tick") if isinstance(world_obj, dict) else None,
        "season_start_tick": world_obj.get("season_start_tick") if isinstance(world_obj, dict) else None,
        "season_length_ticks": world_obj.get("season_length_ticks") if isinstance(world_obj, dict) else None,
    }
    _write_json_file(out_dir / "season_export.json", payload)


def _export_diagnostics(out_dir: Path, *, tick: int, workdir: Path) -> None:
    files = ["world.json", "players.json", "villages.json", "events.jsonl"]
    existence = {name: bool((workdir / name).exists()) for name in sorted(files)}
    payload = {"schema": "diagnostics_v1", "last_tick": int(tick), "file_existence": existence}
    _write_json_file(out_dir / "diagnostics.json", payload)


def _export_health(out_dir: Path, *, tick: int, written_files: List[str], errors: List[str]) -> None:
    exports_map = {name: bool((out_dir / name).exists()) for name in sorted(written_files)}
    payload = {
        "schema": "game_health_v1",
        "status": "ok" if len(errors) == 0 else "error",
        "tick": int(tick),
        "exports_count": int(len(written_files)),
        "errors_count": int(len(errors)),
        "exports": exports_map,
    }
    _write_json_file(out_dir / "health.json", payload)


def _export_index(out_dir: Path, *, tick: int) -> None:
    """Create INDEX.json containing hashes of all exports in out_dir.

    Tests in this repo historically used two shapes for "exports":
      - dict mapping export_name -> {path, sha256}
      - list of {file, hash}

    To keep the exporter deterministic and explicit, we write:
      - exports (dict) as the canonical shape
      - exports_list (list) as backward-compatible shape
    """
    exports: Dict[str, Dict[str, str]] = {}
    for p in sorted([x for x in out_dir.iterdir() if x.is_file()]):
        name = p.name
        exports[name] = {"path": f"game/out/{name}", "sha256": _sha256_file(p)}
    exports_list = [{"file": k, "hash": exports[k]["sha256"]} for k in sorted(exports.keys())]
    payload = {
        "schema": "game_export_index_v1",
        "tick": int(tick),
        "exports": {k: exports[k] for k in sorted(exports.keys())},
        "exports_list": exports_list,
    }
    _write_json_file(out_dir / "INDEX.json", payload)


def export_game_product_artifacts_v1(*, repo_root: str, workdir: str) -> Dict[str, Any]:
    """Export game artifacts into repo_root/game/out.

Inputs:
  - repo_root: filesystem path to repo root
  - workdir: filesystem path to game workdir

Returns:
  {"written": [...], "errors": [...], "ok": bool, "artifacts": {...}}
"""
    repo_path = Path(repo_root)
    work_path = Path(workdir)
    out_dir = repo_path / "game" / "out"

    errors: List[str] = []
    written: List[str] = []
    artifacts: Dict[str, Any] = {}

    # Ensure ops/ exists early (audit file must be creatable even on failure)
    _ops_dir(work_path).mkdir(parents=True, exist_ok=True)

    # Always attempt to read tick for audit context
    tick = _safe_read_world_tick(work_path)

    # Lock guard applies to append-only tick_events export.
    lock_acquired = _acquire_lock(work_path)

    # --- Load inputs (each may fail independently; failures are audited + collected) ---
    world_obj: Any = {}
    world_raw = "{}"
    try:
        if (work_path / "world.json").exists():
            world_obj, world_raw = _read_json(work_path / "world.json")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
        errors.append(f"tick_snapshot.json: world.json read failed: {exc.__class__.__name__}")
        _append_audit(work_path, code="TICK_SNAPSHOT_EXPORT_FAIL", error="world.json read/parse failed", artifact="tick_snapshot.json", tick=tick)

    players_obj: Any = {}
    try:
        if (work_path / "players.json").exists():
            players_obj, _raw = _read_json(work_path / "players.json")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
        errors.append(f"tick_snapshot.json: players.json read failed: {exc.__class__.__name__}")
        _append_audit(work_path, code="TICK_SNAPSHOT_EXPORT_FAIL", error="players.json read/parse failed", artifact="tick_snapshot.json", tick=tick)

    villages_obj: Any = {}
    try:
        if (work_path / "villages.json").exists():
            villages_obj, _raw = _read_json(work_path / "villages.json")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
        errors.append(f"economy_snapshot.json: villages.json read failed: {exc.__class__.__name__}")
        _append_audit(work_path, code="ECONOMY_SNAPSHOT_EXPORT_FAIL", error="villages.json read/parse failed", artifact="economy_snapshot.json", tick=tick)

    # events.jsonl is parsed only as lines (not JSON parsed) for append-only.
    events_lines_in = 0
    try:
        if (work_path / "events.jsonl").exists():
            lines = (work_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
            events_lines_in = len([ln for ln in lines if ln.strip() != ""])
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"tick_events.jsonl: events.jsonl read failed: {exc.__class__.__name__}")
        _append_audit(work_path, code="TICK_EVENTS_EXPORT_FAIL", error="events.jsonl read failed", artifact="tick_events.jsonl", tick=tick)

    # Ensure out_dir exists only if we are going to write artifacts.
    try:
        out_dir = _ensure_out_dir(repo_path)
    except OSError as exc:
        errors.append(f"out_dir: cannot create: {exc.__class__.__name__}")

    # --- Write snapshot/economy/season/diagnostics ---
    if out_dir.exists():
        try:
            _export_tick_snapshot(out_dir, tick=tick, world_raw=world_raw, players_obj=players_obj, villages_obj=villages_obj, events_lines=events_lines_in)
            written.append("tick_snapshot.json")
        except (OSError, UnicodeEncodeError, UnicodeDecodeError, ValueError, TypeError) as exc:
            errors.append(f"tick_snapshot.json: write failed: {exc.__class__.__name__}")
            _append_audit(work_path, code="TICK_SNAPSHOT_EXPORT_FAIL", error="tick snapshot write failed", artifact="tick_snapshot.json", tick=tick)

        try:
            _export_economy_snapshot(out_dir, tick=tick, villages_obj=villages_obj)
            written.append("economy_snapshot.json")
        except (OSError, UnicodeEncodeError, UnicodeDecodeError, ValueError, TypeError) as exc:
            errors.append(f"economy_snapshot.json: write failed: {exc.__class__.__name__}")
            _append_audit(work_path, code="ECONOMY_SNAPSHOT_EXPORT_FAIL", error="economy snapshot write failed", artifact="economy_snapshot.json", tick=tick)

        try:
            _export_season(out_dir, world_obj=world_obj)
            written.append("season_export.json")
        except (OSError, UnicodeEncodeError, UnicodeDecodeError, ValueError, TypeError) as exc:
            errors.append(f"season_export.json: write failed: {exc.__class__.__name__}")
            _append_audit(work_path, code="SEASON_EXPORT_FAIL", error="season export write failed", artifact="season_export.json", tick=tick)

        try:
            _export_diagnostics(out_dir, tick=tick, workdir=work_path)
            written.append("diagnostics.json")
        except (OSError, UnicodeEncodeError, UnicodeDecodeError, ValueError, TypeError) as exc:
            errors.append(f"diagnostics.json: write failed: {exc.__class__.__name__}")
            _append_audit(work_path, code="DIAGNOSTICS_EXPORT_FAIL", error="diagnostics write failed", artifact="diagnostics.json", tick=tick)

    # --- Append-only tick_events export ---
    if out_dir.exists():
        if not lock_acquired:
            _append_audit(work_path, code="EXPORT_LOCK_HELD", error="Lock file exists, skipping append", artifact="tick_events.jsonl", tick=tick)
            errors.append("tick_events.jsonl: export lock held")
        else:
            try:
                offsets = _load_offsets(work_path)
                prev = int(offsets.get("events_last_line", 0))
                # Read source lines
                src_lines = []
                if (work_path / "events.jsonl").exists():
                    src_lines = (work_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
                src_lines = [ln for ln in src_lines if ln.strip() != ""]
                new_lines = src_lines[prev:]
                dest = out_dir / "tick_events.jsonl"
                if len(new_lines) > 0:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with open(dest, "a", encoding="utf-8", newline="\n") as f:
                        for ln in new_lines:
                            f.write(ln.strip() + "\n")
                # Update offsets (even if no new lines)
                offsets["events_last_line"] = int(len(src_lines))
                _save_offsets(work_path, offsets)
                if "tick_events.jsonl" not in written:
                    written.append("tick_events.jsonl")
                artifacts["events_last_line"] = int(len(src_lines))
            except (OSError, UnicodeDecodeError, UnicodeEncodeError, ValueError, TypeError) as exc:
                errors.append(f"tick_events.jsonl: export failed: {exc.__class__.__name__}")
                _append_audit(work_path, code="TICK_EVENTS_EXPORT_FAIL", error="tick events export failed", artifact="tick_events.jsonl", tick=tick)
            finally:
                _release_lock(work_path)

    # Safety: if we acquired the lock but didn't hit the append section above (e.g. out_dir creation failed),
    # ensure we release it here.
    if lock_acquired:
        _release_lock(work_path)

    # --- INDEX + health (always try if out_dir exists) ---
    if out_dir.exists():
        try:
            _export_index(out_dir, tick=tick)
            if "INDEX.json" not in written:
                written.append("INDEX.json")
        except (OSError, UnicodeDecodeError, UnicodeEncodeError, ValueError, TypeError):
            errors.append("INDEX.json: write failed")

        try:
            _export_health(out_dir, tick=tick, written_files=[x for x in written if x not in ("health.json",)], errors=errors)
            if "health.json" not in written:
                written.append("health.json")
        except (OSError, UnicodeDecodeError, UnicodeEncodeError, ValueError, TypeError):
            errors.append("health.json: write failed")

    ok = len(errors) == 0
    return {"ok": ok, "errors": errors, "written": sorted(set(written)), "artifacts": artifacts}
