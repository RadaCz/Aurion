r"""Convenience wrapper for running the deterministic MVP game tick.

The canonical runner lives in `game/mvp`. This small script exists because
users expect a `tools/game_tick_runner.py` entrypoint.

Examples (PowerShell):
  python .\tools\game_tick_runner.py game_work --init --ticks 1
"""

import argparse
import os
import sys
from pathlib import Path

# ensure repo root on sys.path (Windows-friendly when run as a script)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game.mvp.tick_runner import init_workdir, run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.game_tick")
    ap.add_argument("workdir", help="game workdir root (e.g., game_work)")
    ap.add_argument("--init", action="store_true", help="initialize workdir if missing")
    ap.add_argument("--ticks", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)

    if args.init:
        init_workdir(args.workdir, seed=args.seed)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    res = run(args.workdir, contract_path=contract, ticks=args.ticks)
    print(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
