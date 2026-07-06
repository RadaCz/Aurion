"""Phase 5: Blackout runner with metrics gates.

Runs blackout test and enforces metrics gates.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure repo root on path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.blackout_test import main as blackout_main


def main() -> int:
    """Run blackout test with metrics gates."""
    import argparse

    ap = argparse.ArgumentParser(description="Blackout runner with metrics gates")
    ap.add_argument("--profile", default="smoke", help="Blackout profile (smoke/balance/load/soak)")
    ap.add_argument("--workdir", default=None, help="Workdir (default: game_work_blackout)")
    ap.add_argument("--reset", action="store_true", help="Reset workdir before run")
    ap.add_argument(
        "--min-tps",
        type=float,
        default=2.0,
        help="Minimum ticks per second (default: 2.0)",
    )
    ap.add_argument(
        "--max-reject-ratio",
        type=float,
        default=0.70,
        help="Maximum rejected command ratio (default: 0.70)",
    )
    args = ap.parse_args()

    # Run blackout test
    blackout_args = ["--profile", args.profile]
    if args.workdir:
        blackout_args.extend(["--workdir", args.workdir])
    if args.reset:
        blackout_args.append("--reset")

    exit_code = blackout_main(blackout_args)
    if exit_code != 0:
        print(f"[FAIL] Blackout test failed with exit code {exit_code}")
        return exit_code

    # Read and verify metrics
    workdir = Path(args.workdir or "game_work_blackout")
    report_path = workdir / "reports" / f"blackout_{args.profile}.json"
    if not report_path.exists():
        print(f"[FAIL] Report not found: {report_path}")
        return 1

    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("status") != "ok":
        print(f"[FAIL] Blackout status not ok: {report.get('status')}")
        return 1

    # Check metrics gates
    ops = report.get("ops", {})
    tps = float(ops.get("ticks_per_second", 0.0))
    if tps < args.min_tps:
        print(f"[FAIL] TPS {tps:.3f} < {args.min_tps:.3f}")
        return 1

    cmds = report.get("commands", {})
    reject_ratio = float(cmds.get("rejected_ratio", 1.0))
    if reject_ratio > args.max_reject_ratio:
        print(f"[FAIL] Reject ratio {reject_ratio:.3f} > {args.max_reject_ratio:.3f}")
        return 1

    print(f"[OK] Blackout gates passed: tps={tps:.3f}, reject_ratio={reject_ratio:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
