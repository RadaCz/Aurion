from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.ui]

import subprocess
import sys
from pathlib import Path

def test_ui_runtime_smoke_tool() -> None:
    repo = Path(__file__).resolve().parents[1]
    cmd = [sys.executable, "-m", "tools.ui_runtime_smoke"]
    p = subprocess.run(cmd, cwd=str(repo), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert p.returncode == 0, p.stdout
