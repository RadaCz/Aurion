from __future__ import annotations

"""Game Artifact Index Export.

Purpose (v246):
  - Materialize a minimal, deterministic set of game artifacts in work_root
  - Write a canonical index (game_index.json) for export bundles
  - Emit a locked, hashable report (reports/game_artifact_index.json)

Outputs (under work_root):
  - game/out/game_index.json
  - game/out/artifacts/* (minimal deterministic set)
  - reports/game_artifact_index.json

Determinism rules:
  - No timestamps
  - Only seed-driven content
  - All paths are relative POSIX paths
  - All listings are sorted (Path.rglob + sorted(key=as_posix))
  - Canonical JSON dumps
"""

import hashlib
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    if tmp.exists():
        try:
            tmp.unlink()
        except OSError:
            pass
    tmp.write_bytes(data)
    if path.exists():
        path.unlink()
    tmp.replace(path)


def _compute_inputs_hash(*, repo_root: Path) -> str:
    contract_path = repo_root / "game" / "contracts" / "game_artifact_index_contract_v1.json"
    tool_path = repo_root / "tools" / "game_artifact_index_export.py"

    manifest: Dict[str, Any] = {
        "schema": "game_artifact_index_inputs_v1",
        "files": [
            {
                "path": contract_path.relative_to(repo_root).as_posix(),
                "sha256": _sha256_file(contract_path) if contract_path.is_file() else "",
            },
            {
                "path": tool_path.relative_to(repo_root).as_posix(),
                "sha256": _sha256_file(tool_path) if tool_path.is_file() else "",
            },
        ],
    }
    return _sha256_bytes(canonical_dumps(manifest).encode("utf-8"))


def export_game_artifact_index(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    out_root = work_root / "game" / "out"
    # Product payload artifacts live under game/out to keep paths OS-agnostic.
    artifacts_dir = out_root / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    # Minimal deterministic artifacts.
    # Always (re)write with deterministic bytes (idempotent: same bytes => stable).
    minimap = artifacts_dir / "minimap.txt"
    readme = artifacts_dir / "readme.txt"
    state = artifacts_dir / "mvp_state.json"

    minimap_bytes = (
        "AURION_GAME_MINIMAP_V1\n"
        f"seed={int(seed)}\n"
        f"sig={_sha256_bytes(f'minimap:{int(seed)}'.encode('utf-8'))}\n"
    ).encode("utf-8")

    readme_bytes = (
        "Aurion Game MVP artifacts\n"
        "Deterministic export payload for MVP_READY stage.\n"
    ).encode("utf-8")

    state_obj: Dict[str, Any] = {
        "schema": "game_state_stub_v1",
        "schema_version": 1,
        "seed": int(seed),
        "world": {"ticks": 3, "villages": 1},
        "resources_total": {"wood": 10, "clay": 10, "iron": 10, "food": 10},
    }
    state_bytes = canonical_dumps(state_obj).encode("utf-8")

    _write_atomic(minimap, minimap_bytes)
    _write_atomic(readme, readme_bytes)
    _write_atomic(state, state_bytes)

    # Build index deterministically.
    items: List[Dict[str, Any]] = []
    paths = sorted(artifacts_dir.rglob("*"), key=lambda p: p.as_posix())
    for p in paths:
        if not p.is_file():
            continue
        # Do not include the artifacts index file itself in the report.items list.
        # It may be updated as a copy of the production index during the same run,
        # which would otherwise create a transient sha mismatch.
        if p.name == "index.json":
            continue
        # Index paths are relative to game/out.
        rel = p.relative_to(out_root).as_posix()  # artifacts/<name>
        b = p.read_bytes()
        items.append({"path": rel, "sha256": _sha256_bytes(b), "bytes": int(len(b))})

    # Enforce lexicographic ordering by path.
    items = sorted(items, key=lambda x: str(x.get("path") or ""))

    # v250: include a small, deterministic pipeline summary in the *index file*
    # (not in report.items) so MVP_READY can be audited without breaking the
    # scoreboard hard-lock that report.items paths must be artifacts/*.
    def _file_meta(rel_to_out_root: str) -> Dict[str, Any]:
        fp = out_root / rel_to_out_root
        if not fp.is_file():
            return {"path": rel_to_out_root, "sha256": "", "bytes": 0}
        b = fp.read_bytes()
        return {"path": rel_to_out_root, "sha256": _sha256_bytes(b), "bytes": int(len(b))}

    snapshot_meta = _file_meta("game_world_snapshot.json")
    battle_meta = _file_meta("artifacts/battle_replays.json")
    economy_meta = _file_meta("artifacts/economy_ledger.json")
    map_meta = _file_meta("artifacts/map_tiles.json")

    inputs_hash = _compute_inputs_hash(repo_root=repo_root)
    index_obj: Dict[str, Any] = {
        "schema": "game_artifact_index_v1",
        "schema_version": 1,
        "generated_by": "tools/game_artifact_index_export.py",
        "inputs_hash": str(inputs_hash),
        "index": items,
        "pipeline": {
            "stage": "MVP_READY",
            "world_snapshot": snapshot_meta,
            "battle_replays": battle_meta,
            "economy_ledger": economy_meta,
            "map_tiles": map_meta,
        },
    }
    index_bytes = canonical_dumps(index_obj).encode("utf-8")

    index_path = out_root / "game_index.json"
    _write_atomic(index_path, index_bytes)

    # Store the same bytes inside the artifacts folder so the export bundle
    # can include a single, canonical index payload alongside the artifacts.
    index_in_artifacts_path = artifacts_dir / "index.json"
    _write_atomic(index_in_artifacts_path, index_bytes)

    report_obj: Dict[str, Any] = {
        "schema": "game_artifact_index_v1",
        "schema_version": 1,
        "ok": True,
        "generated_by": "tools/game_artifact_index_export.py",
        "inputs_hash": str(inputs_hash),
        "index_path": (Path("game") / "out" / "game_index.json").as_posix(),
        "index_sha256": _sha256_bytes(index_bytes),
        "items": items,
    }
    report_path = work_root / "reports" / "game_artifact_index.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    _write_atomic(report_path, canonical_dumps(report_obj).encode("utf-8"))
    return report_path


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export deterministic game artifact index + minimal artifacts")
    p.add_argument("--work-root", required=True)
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_artifact_index(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
