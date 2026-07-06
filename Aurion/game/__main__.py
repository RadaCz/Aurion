# DEPRECATED: legacy scratch (use game/mvp). See game/README.md

import argparse, os
from game.state import load, save, new_state
from game.tick import apply_tick

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("state_path")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--ticks", type=int, default=1)
    args = ap.parse_args()

    if args.init and not os.path.exists(args.state_path):
        save(args.state_path, new_state())

    s = load(args.state_path)
    for _ in range(args.ticks):
        s = apply_tick(s)
    save(args.state_path, s)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
