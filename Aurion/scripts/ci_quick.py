"""CI Quick Gate (deterministic).

Goal
----
Provide a single, cross-platform entry point that validates:

1) Repo invariants that must never drift (freeze manifest, status marker).
2) Code parses (compileall) + known hot-spot structural guards.
3) A focused pytest lane that approximates "playable" + key guards.
4) Optional ruff (if installed) for consistent linting.

This script is intentionally conservative: it avoids introducing
heavy new policy checks that would cause mass churn.

Exit codes
----------
0 = PASS
non-zero = FAIL
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def _run(cmd: list[str], cwd: Path, timeout_seconds: int | None) -> int:
    """Run a command deterministically (no shell), returning its exit code."""
    env = dict(os.environ)
    # Stabilize hash randomization for Python processes.
    env.setdefault("PYTHONHASHSEED", "0")
    try:
        r = subprocess.run(cmd, cwd=str(cwd), env=env, timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        # Deterministic failure mode: explicit non-zero exit.
        return 124
    return int(r.returncode)


def _python(repo_root: Path, args: list[str], timeout_seconds: int | None) -> int:
    return _run([sys.executable] + args, repo_root, timeout_seconds)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(add_help=True)
    p.add_argument(
        "--xdist",
        action="store_true",
        help="Run the pytest lane with pytest-xdist when available.",
    )
    p.add_argument(
        "--xdist-workers",
        type=str,
        default="2",
        help='xdist worker count (default: "2").',
    )
    p.add_argument(
        "--skip-botlane",
        action="store_true",
        help="Skip BOT_LANE drift check.",
    )
    p.add_argument(
        "--timeout-seconds",
        type=int,
        default=900,
        help="Per-step timeout in seconds (default: 900).",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    ns = _parse_args(sys.argv[1:] if argv is None else argv)
    repo_root = Path(__file__).resolve().parents[1]

    # Keep timeouts deterministic. A step timing out is a hard FAIL (exit 124).
    timeout_seconds: int | None = int(ns.timeout_seconds) if int(ns.timeout_seconds) > 0 else None

    steps: list[tuple[str, list[str]]] = []

    # 1) Freeze manifest must verify.
    steps.append(("freeze_manifest_verify", ["scripts/freeze_manifest.py", "--verify"]))

    # 2) Parse-level safety: compile Python sources.
    # (This is a strict parse check; semantics are handled by pytest.)
    steps.append(
        (
            "compileall",
            [
                "-m",
                "compileall",
                "-q",
                "aurion_core",
                "studio",
                "game",
                "clients",
                "tools",
                "scripts",
            ],
        )
    )

    # 3) Known hot-spot structural guard.
    steps.append(("service_py_guard", ["scripts/service_py_guard.py"]))

    # 4) Optional lint: ruff (only if installed). Keep it small.
    if shutil.which("ruff") is not None:
        steps.append(("ruff_check", ["-m", "ruff", "check", "."]))
        # NOTE: `ruff format --check` is intentionally NOT gated. The repo has not
        # adopted ruff's formatter (the large majority of files differ from its style),
        # so enforcing it here would be exactly the "heavy policy check that causes
        # mass churn" this script's docstring says to avoid (and which the
        # pyproject [tool.ruff.lint] comment also avoids). Lint correctness
        # (`ruff check`) IS gated. To opt into formatting later: `ruff format .`.

    # 5) Focused pytest lane: "playable" + key guards.
    # Keep it explicit and stable.
    pytest_files = [
        "tests/test_15min_playtest_loop.py",
        "tests/test_play_10min_sim.py",
        "tests/test_long_run_sim_writes_report.py",
        "tests/test_beta_auto60s_flow_produces_report_and_replay_v1.py",
        "tests/test_onboarding_gear_loop_end_to_end_v1.py",
        "tests/test_tutorial_questline_v2.py",
        "tests/test_ui_browser_smoke_flow_contract.py",
        "tests/test_test_manifest_v1.py",
        "tests/test_ui_js_node_check_v1.py",
        "tests/test_freeze_manifest_verify.py",
    ]
    pytest_cmd: list[str] = ["-m", "pytest", "-q"]
    if ns.xdist:
        # Only enable if plugin is installed; otherwise keep deterministic single-process lane.
        # pytest-xdist registers the -n option; without it, pytest will error.
        probe = subprocess.run(
            [sys.executable, "-m", "pytest", "-h"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": "0"},
        )
        if probe.returncode == 0 and "-n numprocesses" in (probe.stdout + probe.stderr):
            pytest_cmd = ["-m", "pytest", "-q", "-n", str(ns.xdist_workers), "--dist", "loadgroup"]

    steps.append(("pytest_quick", pytest_cmd + pytest_files))

    # 6) BOT_LANE drift check (no pytest duplication). This is the pacing drift alarm.
    # The baseline file is stored in repo (bot_lane_baseline_v1.json).
    if not ns.skip_botlane:
        steps.append(
            (
                "bot_lane_drift_check",
                [
                    "-m",
                    "tools.bot_lane_run",
                    "--mode",
                    "check",
                    "--ticks",
                    "120",
                    "--seed",
                    "1",
                    "--skip-pytest",
                ],
            )
        )

    for name, args in steps:
        rc = _python(repo_root, args, timeout_seconds)
        if rc != 0:
            print(f"VERDICT: FAIL - step={name} exit={rc}", file=sys.stderr)
            return rc

    print("VERDICT: PASS", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
