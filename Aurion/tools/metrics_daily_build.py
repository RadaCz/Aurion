"""Build/refresh metrics_daily.json for a workdir.

Usage:
  python tools/metrics_daily_build.py --workdir <path>

This scans activity_events.jsonl and writes metrics_daily.json.
"""

from __future__ import annotations

import argparse

from game.mvp.metrics import update_metrics_from_activity


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args()

    m = update_metrics_from_activity(args.workdir)
    days = m.get("days") if isinstance(m, dict) else None
    n = len(days) if isinstance(days, dict) else 0
    print("ok", "days=", n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
