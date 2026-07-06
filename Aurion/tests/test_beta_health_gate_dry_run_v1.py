from __future__ import annotations

import subprocess
import sys


def test_beta_health_gate_dry_run_prints_plan_v1() -> None:
    cmd = [sys.executable, "-m", "tools.verify.beta_health_gate", "--dry-run"]
    out = subprocess.check_output(cmd, text=True)
    assert "[AURION][BETA_HEALTH]" in out
    assert "http://127.0.0.1:17070/" in out
    assert "http://127.0.0.1:18080/health" in out
    assert "http://127.0.0.1:18098/api/health" in out
