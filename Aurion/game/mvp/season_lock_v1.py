from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aurion_core.canonical_json import canonical_hash


def _as_int(x: Any, default: int) -> int:
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, int):
        return int(x)
    if isinstance(x, str) and x.strip().lstrip("-").isdigit():
        return int(x)
    return int(default)


def _as_str(x: Any, default: str) -> str:
    if isinstance(x, str):
        return x
    return str(default)


def _norm_relpath(p: Path) -> str:
    # Always use forward slashes for cross-platform determinism.
    return "/".join(p.parts)


def _hash_repo_json_tree(repo_root: Path, rel_dir: str) -> Tuple[str, Dict[str, str]]:
    base = (repo_root / rel_dir).resolve()
    entries: Dict[str, str] = {}
    if not base.exists() or not base.is_dir():
        return canonical_hash({}), entries

    files = sorted([p for p in base.rglob("*.json") if p.is_file()], key=lambda x: _norm_relpath(x.relative_to(repo_root)))
    for p in files:
        rel = p.relative_to(repo_root)
        key = _norm_relpath(rel)
        obj = json.loads(p.read_text(encoding="utf-8"))
        entries[key] = canonical_hash(obj)
    combined = canonical_hash(entries)
    return combined, entries


def build_season_lock_v1(*, repo_root: Path, world: Dict[str, Any], workdir: str, tick: int) -> Dict[str, Any]:
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    season = world.get("season") if isinstance(world.get("season"), dict) else {}

    ruleset_snapshot = {
        "params": params,
        "season": season,
    }
    ruleset_hash = canonical_hash(ruleset_snapshot)

    content_hash, content_entries = _hash_repo_json_tree(repo_root, "game/content")
    config_hash, config_entries = _hash_repo_json_tree(repo_root, "game/config")
    content_bundle = {
        "game/content": {"combined_hash": content_hash, "files": content_entries},
        "game/config": {"combined_hash": config_hash, "files": config_entries},
    }
    content_hash_all = canonical_hash(content_bundle)

    # If constitution snapshot exists, include its hash as part of the lock.
    wd = Path(workdir)
    ops = wd / "ops"
    sid = _as_str(season.get("season_id"), "S1") or "S1"
    constitution_hash = ""
    snap_path = ops / f"constitution_snapshot_{sid}.json"
    if snap_path.exists():
        snap_obj = json.loads(snap_path.read_text(encoding="utf-8"))
        constitution_hash = canonical_hash(snap_obj)

    return {
        "schema": "season_lock_v1",
        "season_id": sid,
        "start_tick": _as_int(season.get("start_tick"), 0),
        "snapshot_tick": int(tick),
        "meta": {
            "ruleset_hash": str(ruleset_hash),
            "content_hash": str(content_hash_all),
            "constitution_hash": str(constitution_hash),
        },
        "snapshots": {
            "ruleset_snapshot": ruleset_snapshot,
            "content_snapshot": content_bundle,
        },
    }


def write_season_lock_v1(
    *,
    repo_root: Path,
    workdir: str,
    world: Dict[str, Any],
    tick: int,
    write_json,
) -> Optional[Dict[str, Any]]:
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    sid = _as_str(season.get("season_id"), "S1") or "S1"

    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    lock_path = ops / f"season_lock_{sid}.json"
    proof_path = ops / f"season_lock_proof_{sid}.json"

    lock_obj = build_season_lock_v1(repo_root=repo_root, world=world, workdir=workdir, tick=tick)
    lock_hash = canonical_hash(lock_obj)
    write_json(lock_path, lock_obj)
    write_json(proof_path, {"schema": "season_lock_proof_v1", "season_id": sid, "hash": lock_hash})
    return lock_obj
