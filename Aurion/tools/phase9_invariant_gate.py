"""Phase 9: Invariant Gate (OPS-only)

Purpose
  - Run invariant_runner over one or more workdirs.
  - Fail closed if any HARD invariant fails.

This tool does not change game truth.

Usage:
  python -m tools.phase9_invariant_gate --workdir game_work_blackout --workdir game_work_balance

Exit codes:
  0 = PASS (all workdirs hard_ok=true)
  2 = FAIL (at least one workdir hard_ok=false)
  3 = FAIL (execution / missing report)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _run_invariant_runner(*, repo_root: Path, workdir: Path) -> int:
    cmd = [
        sys.executable,
        "-m",
        "tools.invariant_runner",
        "--workdir",
        str(workdir),
        "--out",
        "ops/invariant_report.json",
    ]
    proc = subprocess.run(cmd, cwd=str(repo_root))
    return int(proc.returncode)


def _evaluate_report(*, workdir: Path) -> tuple[bool, Path, Dict[str, Any]]:
    report_path = workdir / "ops" / "invariant_report.json"
    if not report_path.exists():
        return False, report_path, {}
    report = _read_json(report_path)
    hard_ok = bool(report.get("hard_ok"))
    return hard_ok, report_path, report


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.phase9_invariant_gate")
    ap.add_argument(
        "--workdir",
        action="append",
        required=True,
        help="workdir path (repeatable)",
    )
    args = ap.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    workdirs = [Path(w) for w in (args.workdir or [])]

    # Run invariant_runner for each workdir.
    for wd in workdirs:
        rc = _run_invariant_runner(repo_root=repo_root, workdir=wd)
        # invariant_runner returns 0 (hard_ok) or 2 (hard_fail). Any other code is execution failure.
        if rc not in {0, 2}:
            print(f"[AURION][PHASE9] FAIL invariant_runner_rc={rc} workdir={wd}")
            return 3

    # Evaluate reports.
    any_fail = False
    for wd in workdirs:
        hard_ok, rp, rep = _evaluate_report(workdir=wd)
        if not hard_ok:
            any_fail = True
            violations = rep.get("violations") if isinstance(rep.get("violations"), dict) else {}
            hard = violations.get("hard") if isinstance(violations.get("hard"), list) else []
            print(f"[AURION][PHASE9] HARD_FAIL workdir={wd} report={rp} hard_violations={hard[:10]!r}")
        else:
            print(f"[AURION][PHASE9] OK workdir={wd} report={rp}")

    return 2 if any_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
