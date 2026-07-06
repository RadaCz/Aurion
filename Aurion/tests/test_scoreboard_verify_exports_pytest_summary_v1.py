from __future__ import annotations

import json
from pathlib import Path


def test_scoreboard_verify_exports_pytest_summary_v1(tmp_path: Path) -> None:
    """scoreboard_verify must export reports/pytest_summary.json deterministically.

    Contract:
    - tooling does not run pytest
    - if a user-provided JUnit XML is imported, pytest_summary must reflect it
      (derived from status pytest_evidence when explicit summary is absent)
    """

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    status_dir = work_root / ".aurion" / "status"
    status_dir.mkdir(parents=True, exist_ok=True)
    junit_path = status_dir / "pytest_fullrun.junit.xml"

    # Minimal pytest junitxml: 3 testcases (2 pass, 1 skipped)
    junit_path.write_text(
        """<?xml version=\"1.0\" encoding=\"utf-8\"?>
<testsuite name=\"pytest\" tests=\"3\" errors=\"0\" failures=\"0\" skipped=\"1\">
  <testcase classname=\"t\" name=\"a\" time=\"0.0\" />
  <testcase classname=\"t\" name=\"b\" time=\"0.0\" />
  <testcase classname=\"t\" name=\"c\" time=\"0.0\"><skipped /></testcase>
</testsuite>
""",
        encoding="utf-8",
    )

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

    rep = work_root / "reports" / "pytest_summary.json"
    obj = json.loads(rep.read_text(encoding="utf-8"))
    assert obj.get("schema") == "pytest_summary_v1"
    assert int(obj.get("collected")) == 3
    assert int(obj.get("passed")) == 2
    assert int(obj.get("failed")) == 0
    assert int(obj.get("skipped")) == 1
