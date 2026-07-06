from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _deterministic_replay_ids(*, seed: int) -> List[str]:
    # Keep this tiny and deterministic. We intentionally do NOT inspect runtime game state yet.
    # This is a surface lock: the presence + hashing of the exported artifact is what matters.
    base = int(seed)
    return [f"r{base:04d}", f"r{base + 1:04d}"]


def export_game_battle_replays(*, repo_root: Path, work_root: Path, seed: int) -> Tuple[Path, Path]:
    """Export a minimal deterministic battle replays artifact and its report.

    Writes:
      - artifacts/battle_replays.json (payload)
      - reports/game_battle_replays.json (report)
    """

    _ = repo_root  # reserved for future read-only inputs
    payload_dir = work_root / "game" / "out" / "artifacts"
    payload_dir.mkdir(parents=True, exist_ok=True)
    payload_path = payload_dir / "battle_replays.json"

    ok = True
    reason = ""

    if not payload_path.exists():
        replay_ids = _deterministic_replay_ids(seed=seed)
        artifact_obj: Dict[str, Any] = {
            "schema": "game_battle_replays_artifact_v1",
            "schema_version": 1,
            "replay_ids": replay_ids,
        }
        payload_path.write_text(canonical_dumps(artifact_obj), encoding="utf-8")

    payload_bytes = payload_path.read_bytes()
    payload_sha256 = _sha256_bytes(payload_bytes)

    replay_ids: list[str] = []
    try:
        obj = json.loads(payload_bytes.decode("utf-8"))
        replay_ids_raw = obj.get("replay_ids", [])
        replay_ids = sorted([str(x) for x in list(replay_ids_raw)], key=lambda s: s)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as e:
        ok = False
        reason = f"payload_parse_error:{type(e).__name__}"

    report_payload: Dict[str, Any] = {
        "schema": "game_battle_replays_v1",
        "schema_version": 1,
        "ok": bool(ok),
        "reason": str(reason),
        "seed": int(seed),
        "replays_total": len(replay_ids),
        "replay_ids": list(replay_ids),
        "payload_path": (Path("artifacts") / "battle_replays.json").as_posix(),
        "payload_sha256": str(payload_sha256),
        "generated_by": "tools/game_battle_replays_export.py",
        # inputs_hash is injected by scoreboard_verify meta-enforcement.
        "inputs_hash": "",
    }

    report_path = work_root / "reports" / "game_battle_replays.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(canonical_dumps(report_payload), encoding="utf-8")
    return payload_path, report_path


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export deterministic game battle replays artifact")
    p.add_argument("--work-root", required=True)
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_battle_replays(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
