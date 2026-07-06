from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t0, pytest.mark.smoke]

import subprocess
import sys
from pathlib import Path

def test_chaos_suite_smoke(tmp_path: Path) -> None:
    # Run the deterministic chaos suite in a temp workdir.
    repo = Path(__file__).resolve().parents[1]
    wd = tmp_path / "chaos"
    cmd = [sys.executable, "-m", "tools.chaos_suite", "--workdir", str(wd), "--seed", "0"]
    p = subprocess.run(cmd, cwd=str(repo), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert p.returncode == 0, p.stdout
