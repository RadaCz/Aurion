from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from tools.bot_lane_collect_metrics import collect_metrics, metrics_to_dict, write_metrics_json
from tools.bot_lane_drift import compare_metrics, write_drift_report, write_drift_report_txt


DEFAULT_PYTEST_SUITE: list[str] = [
    "tests/test_15min_playtest_loop.py",
    "tests/test_play_10min_sim.py",
    "tests/test_long_run_sim_writes_report.py",
    "tests/test_beta_auto60s_flow_produces_report_and_replay_v1.py",
    "tests/test_onboarding_gear_loop_end_to_end_v1.py",
    "tests/test_tutorial_questline_v2.py",
    "tests/test_ui_browser_smoke_flow_contract.py",
]


def _run_pytest(repo_root: Path, *, out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    junit = out_dir / "pytest_junit.xml"
    stdout_path = out_dir / "pytest_stdout.txt"
    stderr_path = out_dir / "pytest_stderr.txt"

    cmd = [sys.executable, "-m", "pytest", "-q", "--junitxml", str(junit)] + list(DEFAULT_PYTEST_SUITE)
    r = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    stdout_path.write_text(r.stdout, encoding="utf-8", newline="\n")
    stderr_path.write_text(r.stderr, encoding="utf-8", newline="\n")
    return int(r.returncode)


def _run_long_sim(repo_root: Path, *, workdir: Path, ticks: int, seed: int, out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = out_dir / "sim_stdout.txt"
    stderr_path = out_dir / "sim_stderr.txt"
    cmd = [
        sys.executable,
        "-m",
        "tools.long_run_sim",
        "--workdir",
        str(workdir),
        "--ticks",
        str(int(ticks)),
        "--seed",
        str(int(seed)),
    ]
    r = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    stdout_path.write_text(r.stdout, encoding="utf-8", newline="\n")
    stderr_path.write_text(r.stderr, encoding="utf-8", newline="\n")
    return int(r.returncode)


def _write_summary(path: Path, *, pytest_rc: int, sim_rc: int, metrics: dict, drift_ok: bool | None) -> None:
    out = {
        "schema": "bot_lane_summary_v1",
        "pytest_returncode": int(pytest_rc),
        "sim_returncode": int(sim_rc),
        "metrics": dict(metrics),
        "drift_ok": drift_ok,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(out) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["baseline", "check"], required=True)
    ap.add_argument("--workroot", default="../_bot_lane_wr")
    ap.add_argument("--ticks", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--skip-pytest", action="store_true")
    ap.add_argument("--baseline-path", default="bot_lane_baseline_v1.json")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    workroot = (repo_root / args.workroot).resolve()
    out_dir = workroot / "out" / "bot_lane"
    sim_wd = workroot / "sim"

    # Keep the lane deterministic: always start from a clean sim workdir.
    if sim_wd.exists():
        import shutil

        shutil.rmtree(sim_wd)

    pytest_rc = 0
    if not bool(args.skip_pytest):
        pytest_rc = _run_pytest(repo_root, out_dir=out_dir)
        if pytest_rc != 0:
            _write_summary(out_dir / "bot_lane_summary.json", pytest_rc=pytest_rc, sim_rc=0, metrics={}, drift_ok=None)
            return pytest_rc

    sim_rc = _run_long_sim(repo_root, workdir=sim_wd, ticks=int(args.ticks), seed=int(args.seed), out_dir=out_dir)
    if sim_rc not in (0, 2):
        # Unexpected failure in harness itself.
        _write_summary(out_dir / "bot_lane_summary.json", pytest_rc=pytest_rc, sim_rc=sim_rc, metrics={}, drift_ok=None)
        return sim_rc

    m = collect_metrics(str(sim_wd))
    metrics = metrics_to_dict(m)
    write_metrics_json(str(out_dir / "bot_lane_metrics.json"), m)

    baseline_path = (repo_root / args.baseline_path).resolve()
    if args.mode == "baseline":
        baseline_path.write_text(canonical_dumps(metrics) + "\n", encoding="utf-8", newline="\n")
        _write_summary(out_dir / "bot_lane_summary.json", pytest_rc=pytest_rc, sim_rc=sim_rc, metrics=metrics, drift_ok=None)
        return 0

    # mode == check
    drift = compare_metrics(baseline_path=str(baseline_path), current=metrics)
    write_drift_report(str(out_dir / "bot_lane_drift.json"), drift)
    write_drift_report_txt(str(out_dir / "bot_lane_drift.txt"), drift)
    _write_summary(out_dir / "bot_lane_summary.json", pytest_rc=pytest_rc, sim_rc=sim_rc, metrics=metrics, drift_ok=bool(drift.ok))
    return 0 if drift.ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
