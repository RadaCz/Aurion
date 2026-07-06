from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def _run_scoreboard_verify(repo_root: Path, work_root: Path) -> None:
    cmd = [
        sys.executable,
        "-m",
        "tools.scoreboard_verify",
        "--work-root",
        str(work_root),
        "--seed",
        "1",
    ]
    proc = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    assert proc.returncode == 0, (
        f"scoreboard_verify failed\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


def test_scoreboard_requires_catalog_report_and_objective() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d) / "work"
        _run_scoreboard_verify(repo_root=repo_root, work_root=work_root)

        # Required report must exist and be ok
        rep = work_root / "reports" / "studio_catalog_verify.json"
        assert rep.exists()
        data = json.loads(rep.read_text(encoding="utf-8"))
        assert data.get("ok") is True

        # Truth must mark required reports ok and expose objective
        truth = work_root / "truth" / "scoreboard.json"
        assert truth.exists()
        t = json.loads(truth.read_text(encoding="utf-8"))
        assert t.get("reports_required_ok") is True
        objectives = t.get("objectives") or {}
        assert objectives.get("studio_catalog_ok") is True
