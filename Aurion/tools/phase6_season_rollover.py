"""Phase 6: Season rollover + reports.

Runs season rollover and generates reports.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure repo root on path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.season_rollover import main as season_main


def main(argv=None) -> int:
    """Run season rollover and generate reports."""
    import argparse

    ap = argparse.ArgumentParser(description="Season rollover + reports")
    ap.add_argument("--workdir", required=True, help="Game workdir")
    ap.add_argument("--dry-run", action="store_true", help="Dry run (no changes)")
    args = ap.parse_args(argv)

    # Run season rollover
    season_args = ["--workdir", args.workdir]
    if args.dry_run:
        season_args.append("--dry-run")

    exit_code = season_main(season_args)
    if exit_code != 0:
        print(f"[FAIL] Season rollover failed with exit code {exit_code}")
        return exit_code

    # Verify reports were generated
    workdir = Path(args.workdir)
    reports_dir = workdir / "reports"
    if not reports_dir.exists():
        if args.dry_run:
            print(f"[OK] Dry-run: reports directory not required: {reports_dir}")
            return 0
        print(f"[FAIL] Reports directory not found: {reports_dir}")
        return 2

    # Look for season_end report
    season_reports = sorted(reports_dir.glob("season_end_*.json"), key=lambda p: p.as_posix())
    if season_reports:
        latest = season_reports[-1]
        report = json.loads(latest.read_text(encoding="utf-8"))
        print(f"[OK] Season rollover complete: report={latest.name}")
        print(f"  Season ID: {report.get('season_id')}")
        print(f"  Final tick: {report.get('final_tick')}")
        return 0
    else:
        if args.dry_run:
            print("[OK] Dry-run: season_end report not required")
            return 0
        print("[FAIL] No season_end report found")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
