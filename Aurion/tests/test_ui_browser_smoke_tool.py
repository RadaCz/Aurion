from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.ui]

import json
import subprocess
import sys
from pathlib import Path

def test_ui_browser_smoke_dry_run() -> None:
    root = Path(__file__).resolve().parents[1]
    p = subprocess.run(
        [sys.executable, "-m", "tools.ui_browser_smoke", "--dry-run"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert p.returncode == 0
    data = json.loads(p.stdout.strip())
    assert data.get("ok") is True
    assert isinstance(data.get("browser_exe"), str)
    assert data.get("browser_exe")
