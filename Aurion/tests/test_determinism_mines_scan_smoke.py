from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t0, pytest.mark.smoke, pytest.mark.determinism]

import subprocess
import sys
from pathlib import Path

def test_determinism_mines_scan_smoke_ok() -> None:
    root = Path(__file__).resolve().parents[1]
    cmd = [sys.executable, "-m", "tools.determinism_mines_scan"]
    p = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True)
    assert p.returncode == 0, (p.stdout + "\n" + p.stderr)
