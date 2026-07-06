from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Deterministic Game MVP smoke proof (bootstrap + tick)")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/game_mvp_smoke_proof.json)")
    p.add_argument("--seed", type=int, required=True, help="Deterministic seed")
    return p.parse_args()


def _sha256_bytes(data: bytes) -> str:
    import hashlib

    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _inputs_hash_v1(*, repo_root: Path, seed: int) -> str:
    """Compute a deterministic inputs hash for the proof.

    Contract: seed + bytes of the game contract.
    """

    contract_path = repo_root / "game" / "contracts" / "game_contract_v0.json"
    contract_bytes = b""
    try:
        contract_bytes = contract_path.read_bytes()
    except OSError:
        contract_bytes = b""

    payload = {
        "schema": "game_mvp_smoke_inputs_v1",
        "seed": int(seed),
        "contract_sha256": str(_sha256_bytes(contract_bytes)),
    }
    return _sha256_bytes(canonical_dumps(payload).encode("utf-8"))


def _sum_resources_total(*, villages_obj: Any) -> int:
    total = 0
    if not isinstance(villages_obj, dict):
        return 0
    villages = villages_obj.get("villages")
    if not isinstance(villages, dict):
        return 0
    for _vid, v in sorted(villages.items()):
        if not isinstance(v, dict):
            continue
        res = v.get("resources")
        if not isinstance(res, dict):
            continue
        for _k, val in sorted(res.items()):
            if isinstance(val, int):
                total += int(val)
    return int(total)


def export_game_mvp_smoke_proof(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    """Bootstrap a minimal deterministic game world and tick it N steps.

    This collector must run on a clean work_root. It uses an internal tmp workdir
    under work_root and recreates it each run for determinism.
    """

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    game_wd = work_root / ".aurion" / "tmp" / "game_mvp_smoke_workdir_v1"
    if game_wd.exists():
        shutil.rmtree(game_wd)
    game_wd.mkdir(parents=True, exist_ok=True)

    contract_path = (repo_root / "game" / "contracts" / "game_contract_v0.json").resolve()

    ok = False
    reason = ""
    ticks_ran = 0
    villages_count = 0
    resources_total = 0

    try:
        init_workdir(str(game_wd), seed=int(seed), season_length_ticks=30)
        seed_demo(str(game_wd))

        contract = str(contract_path)
        # Run a bounded number of ticks.
        for _ in range(5):
            run_tick(str(game_wd), contract)
            ticks_ran += 1

        vpath = game_wd / "villages.json"
        vobj: Optional[Any] = None
        if vpath.exists():
            vobj = json.loads(vpath.read_text(encoding="utf-8"))
        if isinstance(vobj, dict):
            villages = vobj.get("villages")
            if isinstance(villages, dict):
                villages_count = int(len(villages))
        resources_total = _sum_resources_total(villages_obj=vobj)

        ok = True
        reason = ""
    except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
        ok = False
        reason = "collector_failed"

    report: Dict[str, Any] = {
        "schema": "game_mvp_smoke_proof_v1",
        "ok": bool(ok),
        "reason": str(reason),
        "seed": int(seed),
        "ticks_ran": int(ticks_ran),
        "villages": int(villages_count),
        "resources_total": int(resources_total),
        "inputs_hash": str(_inputs_hash_v1(repo_root=repo_root, seed=int(seed))),
        "generated_by": "tools/game_mvp_smoke_proof.py",
    }

    out = reports_dir / "game_mvp_smoke_proof.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_game_mvp_smoke_proof(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
