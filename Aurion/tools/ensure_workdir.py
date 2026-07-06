r"""Ops helper: ensure a usable game workdir exists.

Goal
----
Aurion intentionally separates code from world truth (workdir). That is correct
for determinism and audit, but the *creation* of the workdir should not be a
manual step.

This tool:
  - creates the workdir directory
  - initializes minimal truth files if missing (world.json/players.json/villages.json)
  - never overwrites an existing world

Examples
--------
  python -m tools.ensure_workdir --workdir C:\Temp\aurion_game_work
"""

from __future__ import annotations

import argparse
from pathlib import Path

from game.mvp.tick_runner import init_workdir


REQUIRED_FILES = (
    "world.json",
    "players.json",
    "villages.json",
    "commands.jsonl",
    "events.jsonl",
)


def ensure_workdir(workdir: str, seed: int = 1, season_length_ticks: int = 30) -> dict:
    wd = Path(workdir).resolve()
    wd.mkdir(parents=True, exist_ok=True)

    missing = [fn for fn in REQUIRED_FILES if not (wd / fn).exists()]
    initialized = False
    if (wd / "world.json").exists():
        # Existing world: do not overwrite.
        return {"workdir": str(wd), "initialized": False, "missing": missing}

    # If world.json is missing, assume a fresh workdir.
    init_workdir(str(wd), seed=seed, season_length_ticks=season_length_ticks)
    initialized = True
    missing2 = [fn for fn in REQUIRED_FILES if not (wd / fn).exists()]
    return {"workdir": str(wd), "initialized": initialized, "missing": missing2}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.ensure_workdir")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--season-length", type=int, default=30)
    args = ap.parse_args(argv)
    res = ensure_workdir(args.workdir, seed=int(args.seed), season_length_ticks=int(args.season_length))
    print(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
