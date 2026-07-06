from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _write_min_junit_xml(*, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Minimal JUnit XML: two passing testcases.
    path.write_text(
        """<?xml version='1.0' encoding='utf-8'?>
<testsuite name='pytest' tests='2' errors='0' failures='0' skipped='0'>
  <testcase classname='a' name='test_one'/>
  <testcase classname='b' name='test_two'/>
</testsuite>
""",
        encoding="utf-8",
    )


def _run(*, cwd: Path, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    out = (proc.stdout or "").strip()
    # For debugging, keep stderr only when the command failed.
    if proc.returncode != 0 and (proc.stderr or "").strip():
        out = out + "\n" + (proc.stderr or "").strip()
    return int(proc.returncode), out


def test_full_dev_green_run_makes_pytest_objectives_meaningful_and_is_deterministic(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work_root"

    junit_path = work_root / ".aurion" / "status" / "pytest_fullrun.junit.xml"
    _write_min_junit_xml(path=junit_path)

    rc_imp, _ = _run(
        cwd=repo_root,
        args=[
            "-m",
            "tools.pytest_fullrun_junit_import",
            "--work-root",
            str(work_root),
            "--junit-path",
            str(junit_path),
        ],
    )
    assert rc_imp == 0

    # Run scoreboard twice in ship mode (no HTTP export E2E). Output must be byte-identical.
    rc1, out1 = _run(
        cwd=repo_root,
        args=[
            "-m",
            "tools.scoreboard_verify",
            "--work-root",
            str(work_root),
            "--seed",
            "1",
            "--mode",
            "ship",
        ],
    )
    assert isinstance(out1, str) and out1

    rc2, out2 = _run(
        cwd=repo_root,
        args=[
            "-m",
            "tools.scoreboard_verify",
            "--work-root",
            str(work_root),
            "--seed",
            "1",
            "--mode",
            "ship",
        ],
    )

    assert rc1 == rc2
    assert out1 == out2

    obj = json.loads(out1)
    assert obj.get("schema") == "scoreboard_v1_2"

    objectives = obj.get("objectives")
    assert isinstance(objectives, dict)

    # The imported full-run evidence should drive these objectives.
    assert objectives.get("pytest_all_passed") is True
    assert objectives.get("pytest_pass_rate_bps") == 10000
