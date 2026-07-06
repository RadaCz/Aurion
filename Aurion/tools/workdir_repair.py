"""Ops helper: safe workdir repair actions.

Only allows *safe* actions. Today:
  --cleanup-tmp  remove stray *.tmp files after a crash.

Examples:
  python tools/workdir_repair.py game_work --cleanup-tmp
"""

from __future__ import annotations

import argparse
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.workdir_repair")
    ap.add_argument("workdir", help="workdir path")
    ap.add_argument("--cleanup-tmp", action="store_true", help="remove *.tmp files")
    args = ap.parse_args(argv)

    wd = Path(args.workdir).resolve()
    removed: list[str] = []
    if args.cleanup_tmp:
        for p in sorted(wd.rglob("*.tmp"), key=lambda _p: _p.as_posix()):
            try:
                if p.is_file():
                    removed.append(str(p.relative_to(wd)).replace("\\", "/"))
                    p.unlink()
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                pass
    print({"workdir": str(wd), "removed": removed})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
