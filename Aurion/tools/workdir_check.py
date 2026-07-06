"""Ops helper: report basic workdir hygiene.

Safe, read-only by default.

Examples:
  python tools/workdir_check.py game_work
"""

from __future__ import annotations

import argparse
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.workdir_check")
    ap.add_argument("workdir", help="workdir path")
    args = ap.parse_args(argv)

    wd = Path(args.workdir).resolve()
    pending_tmp = sorted([str(p.relative_to(wd)).replace("\\", "/") for p in wd.rglob("*.tmp") if p.is_file()])
    missing = []
    for fn in ("world.json", "players.json", "villages.json", "commands.jsonl", "events.jsonl"):
        if not (wd / fn).exists():
            missing.append(fn)

    print({
        "workdir": str(wd),
        "pending_tmp": pending_tmp,
        "missing": missing,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
