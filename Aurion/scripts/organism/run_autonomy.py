"""Local helper to run Aurion autonomy loop.

This is a convenience wrapper for Windows PowerShell users.
It delegates to the stack supervisor module entrypoint.

NOTE: This script is NOT part of locked deterministic scopes.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def build_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="run_autonomy.py")
    p.add_argument("--queue", default=str(_repo_root() / ".." / "_aurion_work_root" / "queue"))
    p.add_argument("--work-root", default=str(_repo_root() / ".." / "_aurion_work_root"))
    p.add_argument("--mode", default=os.environ.get("AURION_MODE", "prod"))
    p.add_argument("--cycles", "--max-cycles", dest="max_cycles", type=int, default=10)
    p.add_argument("--max-oracle-calls-total", type=int, default=50)
    p.add_argument("--max-failed-items-per-cycle", type=int, default=50)
    p.add_argument("--max-consecutive-no-progress-cycles", type=int, default=10)
    p.add_argument("--max-oracle-timeouts-total", type=int, default=20)
    p.add_argument("--budget-oracle-calls-per-cycle", type=int, default=3)
    p.add_argument("--oracle-timeout-seconds", type=int, default=180)
    return p.parse_args(argv)


def main(argv: list[str]) -> int:
    ns = build_args(argv)

    py = sys.executable
    cmd = [
        py,
        "-m",
        "aurion.tools.stack_supervisor",
        str(ns.queue),
        str(ns.work_root),
        "--enable",
        "studio",
        "game",
        "organism",
        "roadmap",
        "--mode",
        str(ns.mode),
        "--max-cycles",
        str(ns.max_cycles),
        "--max-oracle-calls-total",
        str(ns.max_oracle_calls_total),
        "--max-failed-items-per-cycle",
        str(ns.max_failed_items_per_cycle),
        "--max-consecutive-no-progress-cycles",
        str(ns.max_consecutive_no_progress_cycles),
        "--max-oracle-timeouts-total",
        str(ns.max_oracle_timeouts_total),
        "--budget-oracle-calls-per-cycle",
        str(ns.budget_oracle_calls_per_cycle),
        "--oracle-timeout-seconds",
        str(ns.oracle_timeout_seconds),
    ]

    print("[AUTONOMY] Command:", " ".join(cmd))
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
