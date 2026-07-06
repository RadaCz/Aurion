from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write_text_if_changed(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.exists() and path.read_text(encoding="utf-8") == text:
            return
    except (OSError, UnicodeDecodeError):
        pass
    path.write_text(text, encoding="utf-8")


def _compute_inputs_hash(*, repo_root: Path, seed: int, ticks: int) -> str:
    contract_path = repo_root / "game" / "contracts" / "game_world_snapshot_contract_v1.json"
    tool_path = repo_root / "tools" / "game_world_snapshot_export.py"
    contract_bytes = contract_path.read_bytes() if contract_path.is_file() else b""
    tool_bytes = tool_path.read_bytes() if tool_path.is_file() else b""
    payload = {
        "contract_sha256": _sha256_bytes(contract_bytes),
        "tool_sha256": _sha256_bytes(tool_bytes),
        "seed": int(seed),
        "ticks": int(ticks),
    }
    return _sha256_bytes(canonical_dumps(payload).encode("utf-8"))


def export_game_world_snapshot(*, repo_root: Path, work_root: Path, seed: int, ticks: int = 5) -> Path:
    """Export a deterministic world snapshot into work_root.

    Writes:
      - work_root/game/out/game_world_snapshot.json
      - work_root/reports/game_world_snapshot.json

    The snapshot is produced from a clean scratch workdir so that repeated
    runs over the same work_root are byte-identical.
    """
    if ticks <= 0:
        raise ValueError("ticks must be positive")

    scratch = work_root / ".aurion" / "tmp" / "game_world_snapshot_workdir_v1"
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True, exist_ok=True)

    init_workdir(str(scratch), seed=seed)
    # demo_seed is deterministic and does not currently take a seed argument.
    seed_demo(str(scratch))
    contract_path = repo_root / "game" / "contracts" / "tick_contract_v1.json"
    for _i in range(int(ticks)):
        run_tick(str(scratch), str(contract_path))

    world_path = scratch / "world.json"
    villages_path = scratch / "villages.json"
    if not world_path.is_file() or not villages_path.is_file():
        raise AssertionError("WORLD_SNAPSHOT_MISSING_TRUTH_FILES")

    world_obj = json.loads(_read_text(world_path))
    villages_obj = json.loads(_read_text(villages_path))

    inputs_hash = _compute_inputs_hash(repo_root=repo_root, seed=seed, ticks=ticks)

    snapshot_payload: Dict[str, Any] = {
        "schema": "game_world_snapshot_v1",
        "schema_version": 1,
        "seed": int(seed),
        "ticks_ran": int(ticks),
        "world": world_obj,
        "villages": villages_obj,
        "inputs_hash": str(inputs_hash),
        "generated_by": "tools/game_world_snapshot_export.py",
    }
    snapshot_text = canonical_dumps(snapshot_payload)
    snapshot_out = work_root / "game" / "out" / "game_world_snapshot.json"
    _write_text_if_changed(snapshot_out, snapshot_text)

    snapshot_sha256 = _sha256_bytes(snapshot_text.encode("utf-8"))

    report_payload: Dict[str, Any] = {
        "schema": "game_world_snapshot_report_v1",
        "schema_version": 1,
        "ok": True,
        "reason": "",
        "seed": int(seed),
        "ticks_ran": int(ticks),
        "snapshot_path": (Path("game") / "out" / "game_world_snapshot.json").as_posix(),
        "snapshot_sha256": str(snapshot_sha256),
        "inputs_hash": str(inputs_hash),
        "generated_by": "tools/game_world_snapshot_export.py",
    }
    report_text = canonical_dumps(report_payload)
    report_out = work_root / "reports" / "game_world_snapshot.json"
    _write_text_if_changed(report_out, report_text)

    return snapshot_out


def main() -> int:
    p = argparse.ArgumentParser(description="Export deterministic game world snapshot + report")
    p.add_argument("--work-root", required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--ticks", type=int, default=5)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_world_snapshot(repo_root=repo_root, work_root=work_root, seed=int(args.seed), ticks=int(args.ticks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
