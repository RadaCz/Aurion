from __future__ import annotations

import json
from pathlib import Path


def test_scoreboard_verify_imports_pytest_junitxml_v1(tmp_path: Path) -> None:
    """scoreboard_verify must accept --pytest-junitxml and reflect it in objectives.

    Contract:
    - tooling must not run pytest
    - but if user provides a JUnit XML, it must be imported into status pytest_evidence
      and then exported into reports/pytest_evidence.json
    """

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    status_dir = work_root / ".aurion" / "status"
    status_dir.mkdir(parents=True, exist_ok=True)
    junit_path = status_dir / "pytest_fullrun.junit.xml"

    # Minimal pytest junitxml: 2 passing testcases.
    junit_path.write_text(
        """<?xml version=\"1.0\" encoding=\"utf-8\"?>
<testsuite name=\"pytest\" tests=\"2\" errors=\"0\" failures=\"0\" skipped=\"0\">
  <testcase classname=\"t\" name=\"a\" time=\"0.0\" />
  <testcase classname=\"t\" name=\"b\" time=\"0.0\" />
</testsuite>
""",
        encoding="utf-8",
    )

    # Run ship mode to keep the collector set small and deterministic.
    import subprocess
    import sys

    cmd = [
        sys.executable,
        "-m",
        "tools.scoreboard_verify",
        "--work-root",
        str(work_root),
        "--seed",
        "1",
        "--mode",
        "ship",
        "--pytest-junitxml",
        str(junit_path),
    ]
    proc = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr

    sb_path = work_root / "truth" / "scoreboard.json"
    obj = json.loads(sb_path.read_text(encoding="utf-8"))
    objectives = obj.get("objectives")
    assert isinstance(objectives, dict)
    assert objectives.get("pytest_all_passed") is True
    assert int(objectives.get("pytest_pass_rate_bps")) == 10000
