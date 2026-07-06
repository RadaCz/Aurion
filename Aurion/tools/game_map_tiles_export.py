from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _make_tiles(*, seed: int) -> List[Dict[str, Any]]:
    # Deterministic tiny tile set. No randomness beyond the seed.
    s = int(seed)
    return [
        {"x": 0, "y": 0, "kind": "plain"},
        {"x": 1, "y": 0, "kind": "forest"},
        {"x": 0, "y": 1, "kind": "hill"},
        {"x": 1, "y": 1, "kind": "water" if (s % 2 == 0) else "plain"},
    ]


def export_game_map_tiles(*, repo_root: Path, work_root: Path, seed: int) -> Tuple[Path, Path]:
    """Export a minimal deterministic map tiles artifact and its report.

    Writes:
      - artifacts/map_tiles.json (payload)
      - reports/game_map_tiles.json (report)
    """

    _ = repo_root  # reserved for future read-only inputs
    payload_dir = work_root / "game" / "out" / "artifacts"
    payload_dir.mkdir(parents=True, exist_ok=True)
    payload_path = payload_dir / "map_tiles.json"

    tiles = _make_tiles(seed=seed)
    artifact_obj: Dict[str, Any] = {
        "schema": "game_map_tiles_artifact_v1",
        "schema_version": 1,
        "seed": int(seed),
        "tiles": list(tiles),
    }
    artifact_bytes = canonical_dumps(artifact_obj).encode("utf-8")

    if not payload_path.exists():
        payload_path.write_bytes(artifact_bytes)
    else:
        existing = payload_path.read_bytes()
        if existing != artifact_bytes:
            raise ValueError("map_tiles payload differs from canonical output")

    payload_bytes = payload_path.read_bytes()
    payload_sha256 = _sha256_bytes(payload_bytes)

    report_payload: Dict[str, Any] = {
        "schema": "game_map_tiles_v1",
        "schema_version": 1,
        "ok": True,
        "seed": int(seed),
        "tiles_total": len(tiles),
        "payload_path": (Path("artifacts") / "map_tiles.json").as_posix(),
        "payload_sha256": str(payload_sha256),
        "generated_by": "tools/game_map_tiles_export.py",
        "inputs_hash": "",
    }

    report_path = work_root / "reports" / "game_map_tiles.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(canonical_dumps(report_payload), encoding="utf-8")
    return payload_path, report_path


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export deterministic game map tiles artifact")
    p.add_argument("--work-root", required=True)
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_map_tiles(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
