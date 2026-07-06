from __future__ import annotations

"""Season0 playbook helpers (dev scripts).

These helpers are intentionally simple and deterministic.
No wall-clock.
"""

import argparse
from pathlib import Path
from typing import Dict

from aurion_core.canonical_json import canonical_dumps
from game.mvp.season_v1 import write_season_end_export
from game.mvp.tick_runner import init_workdir
from game.mvp.guardian_unified import freeze_world


def start_season0(*, workdir: str, seed: int, season_length_ticks: int) -> Dict[str, object]:
    init_workdir(workdir, seed=int(seed), season_length_ticks=int(season_length_ticks))
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    cfg = {
        "schema": "season0_config_v1",
        "seed": int(seed),
        "season_length_ticks": int(season_length_ticks),
    }
    (ops / "season0_config.json").write_text(canonical_dumps(cfg) + "\n", encoding="utf-8")
    return {"ok": True, "schema": "season0_start_result_v1", "workdir": str(wd)}


def end_season0(*, workdir: str) -> Dict[str, object]:
    # freeze writes first
    fr = freeze_world(workdir, reason="season0_end")
    # export artifacts (canonical)
    write_season_end_export(workdir)
    return {"ok": True, "schema": "season0_end_result_v1", "freeze": fr}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--season-length-ticks", type=int, default=3000)
    ap.add_argument("--action", choices=["start", "end"], required=True)
    args = ap.parse_args()

    if args.action == "start":
        start_season0(workdir=args.workdir, seed=args.seed, season_length_ticks=args.season_length_ticks)
        return 0
    end_season0(workdir=args.workdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
