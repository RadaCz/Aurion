"""Season end dry-run (no DB).

Goal: simulate a full mini-season lifecycle on a test world:
  load smoke -> metrics -> invariants -> backup -> reconcile -> optional wipe

This script does NOT start servers. It orchestrates offline tools against a given workdir.

Usage:
  python tools/season_dry_run.py --workdir <WD> --keep

Expected workflow:
  1) You run beta stack and load smoke to populate WD.
  2) Stop stack.
  3) Run this script on the same WD to verify season-end ops.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def _run(argv: list[str]) -> None:
    p = subprocess.run(argv, capture_output=True, text=True)
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    if p.returncode != 0:
        raise SystemExit(p.returncode)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--keep", action="store_true", help="do not wipe workdir")
    args = ap.parse_args()

    wd = str(Path(args.workdir).resolve())

    # 1) reconcile + repair (market journal, stale locks, leaderboard rebuild, invariants)
    _run([sys.executable, "tools/repair_reconcile_all.py", "--workdir", wd])

    # 1.5) season end export + hall of fame snapshot
    _run([sys.executable, "tools/season_end_v1.py", "--workdir", wd])

    # 2) metrics
    _run([sys.executable, "tools/metrics_daily_build.py", "--workdir", wd])

    # 3) economy invariants
    _run([sys.executable, "tools/economy_invariants.py", "--workdir", wd])

    # 4) snapshot backup
    _run([sys.executable, "tools/backup_workdir.py", "--workdir", wd, "--rotate", "10"])

    if not args.keep:
        # wipe: delete key json files but keep directory
        # (operator can also use RESET_WORLD.cmd; this is for dry-run sandbox)
        root = Path(wd)
        for name in [
            "world.json",
            "players.json",
            "villages.json",
            "market.json",
            "alliances.json",
            "npc_state.json",
            "activity_events.jsonl",
            "trade_events.jsonl",
            "commands.jsonl",
            "metrics_daily.json",
        ]:
            p = root / name
            try:
                if p.exists():
                    p.unlink()
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                pass
        print("wiped", wd)

    print("OK season dry-run")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
