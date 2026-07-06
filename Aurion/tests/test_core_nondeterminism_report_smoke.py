from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_core_nondeterminism_report_smoke_ok() -> None:
    """Protected scopes must stay free of common nondeterminism sources."""
    root = Path(__file__).resolve().parents[1]
    cmd = [sys.executable, "-m", "tools.nondeterminism_report"]
    p = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True)
    assert p.returncode == 0, (p.stdout + "\n" + p.stderr)
