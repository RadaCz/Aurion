"""Run Aurion Game stack in Vertical Slice (VS1) mode.

This is an *ops convenience wrapper*.
It must not change truth semantics; it only:
  - ensures a workdir exists
  - applies vertical slice VS1 flags into workdir/world_config.json
  - starts the game stack scripts (ticker + bot + miniapp)

Windows users should prefer RUN_VS1.cmd.
"""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

from tools.ensure_workdir import ensure_workdir
from tools.enable_vertical_slice_v1 import enable_vs1


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def run_vs1(workdir: str, every_sec: int = 10) -> int:
    ensure_workdir(workdir, seed=1, season_length_ticks=30)
    enable_vs1(workdir)

    # Use the existing robust Windows script if available.
    # On non-Windows, this can still be useful for CI/local via subprocess.
    cmd = [str(_repo_root() / "RUN_GAME_STACK.cmd"), workdir, str(int(every_sec))]
    env = os.environ.copy()
    return subprocess.call(cmd, env=env, shell=False)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.run_vs1")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--every", type=int, default=10)
    args = ap.parse_args(argv)
    return int(run_vs1(args.workdir, every_sec=int(args.every)))


if __name__ == "__main__":
    raise SystemExit(main())
