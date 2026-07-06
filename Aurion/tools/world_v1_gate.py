"""WORLD v1 gate.

Runs WORLD v1 scenario, then replay proof, then economy invariants.
OPS-only. Writes workdir/reports/world_v1_gate.json.

Exit codes:
  0 PASS
  2 FAIL
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(
        json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    tmp.replace(p)


def run_world_v1_gate(*, repo_root: Path, workdir: Path, seed: int, replay_ticks: int = 5) -> Dict[str, Any]:
    from tools.world_v1_run import run_world_v1
    from tools.phase2_2_replay_proof import run_replay_proof
    from tools.economy_invariants import check_workdir

    wd = workdir.resolve()
    wd.mkdir(parents=True, exist_ok=True)
    (wd / "reports").mkdir(parents=True, exist_ok=True)

    wres = run_world_v1(workdir=wd, seed=int(seed))
    if not bool(wres.ok):
        return {"ok": False, "stage": "world_v1", "world_report": str(wres.report_path)}

    # Optional: season reset ritual (WORLD loop). Disabled by default.
    try:
        from game.mvp.world_config import load_world_config
        from tools.season_reset_v1 import reset_season

        cfg = load_world_config(str(wd))
        season_cfg = cfg.get("season") if isinstance(cfg.get("season"), dict) else {}
        if bool(season_cfg.get("auto_reset")):
            world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
            if isinstance(world, dict) and bool(world.get("frozen")):
                rr = reset_season(workdir=str(wd), reason="auto_reset")
                if not bool(rr.get("ok")):
                    return {"ok": False, "stage": "season_reset", "world_report": str(wres.report_path), "season_reset": rr}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        # OPS-only convenience; never break the gate by throwing.
        pass

    rres = run_replay_proof(repo_root=repo_root, workdir=wd, ticks=int(replay_ticks), seed=int(seed))
    if not bool(rres.get("ok")):
        return {
            "ok": False,
            "stage": "replay_proof",
            "world_report": str(wres.report_path),
            "replay": rres,
        }

    inv = check_workdir(str(wd))
    if ("hard_ok" in inv and not bool(inv.get("hard_ok"))) or ("hard_ok" not in inv and not bool(inv.get("ok"))):
        return {
            "ok": False,
            "stage": "economy_invariants",
            "world_report": str(wres.report_path),
            "invariants": inv,
        }

    return {
        "ok": True,
        "workdir": str(wd),
        "seed": int(seed),
        "replay_ticks": int(replay_ticks),
        "world_report": str(wres.report_path),
        "bundle_hash": wres.bundle_hash,
        "replay": rres,
        "invariants": inv,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.world_v1_gate")
    ap.add_argument("--workdir", default="game_work_world_v1")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--replay_ticks", type=int, default=5)
    args = ap.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    wd = Path(str(args.workdir))

    res = run_world_v1_gate(repo_root=repo_root, workdir=wd, seed=int(args.seed), replay_ticks=int(args.replay_ticks))
    rp = wd / "reports" / "world_v1_gate.json"
    _write_json_atomic(rp, res)

    print(json.dumps(res, indent=2, sort_keys=True, ensure_ascii=False))
    return 0 if bool(res.get("ok")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
