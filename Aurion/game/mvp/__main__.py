from .tick_runner import init_workdir, run
import argparse, os
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir", help="game workdir root")
    ap.add_argument("--init", action="store_true", help="initialize new workdir if missing")
    ap.add_argument("--ticks", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    wd = args.workdir
    if args.init:
        init_workdir(wd, seed=args.seed)

    contract = str(Path(__file__).resolve().parents[1] / "contracts" / "game_contract_v0.json")
    res = run(wd, contract_path=contract, ticks=args.ticks)
    print(res)

if __name__ == "__main__":
    main()
