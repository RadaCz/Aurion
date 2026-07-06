"""Test supervisor restart backoff cycles (Fix 4)."""

from __future__ import annotations

from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _start_studio_subprocess


@pytest.mark.smoke
def test_supervisor_restart_backoff_cycles(tmp_path: Path) -> None:
    """Test that restart backoff works (cycle-based, no time)."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    # Status with studio last restarted at cycle 9
    status = {
        "cycle": 10,
        "processes": {
            "studio": {
                "pid": None,
                "alive": False,
                "last_restart_cycle": 9,
                "restart_count": 1,
            }
        }
    }
    
    # Cycle 10: last_restart_cycle=9, cycle-last_restart=1 < 2 → backoff
    # Note: dry_run returns plan, so we test the actual logic by checking the function behavior
    # In non-dry-run, backoff would be returned when cycle - last_restart < 2
    result = _start_studio_subprocess(
        repo_root=repo_root,
        work_root=work_root,
        studio_workdir=work_root / "studio_work",
        port=8099,
        dry_run=False,  # Not dry-run to test backoff logic
        current_cycle=10,
        status=status,
    )
    
    # Should backoff (cycle 10 - last_restart 9 = 1 < 2)
    assert result.get("backoff") is True, "Should backoff when cycle - last_restart < 2"
    assert result.get("alive") is False
    
    # Cycle 11: last_restart_cycle=9, cycle-last_restart=2 >= 2 → restart allowed
    status["cycle"] = 11
    result2 = _start_studio_subprocess(
        repo_root=repo_root,
        work_root=work_root,
        studio_workdir=work_root / "studio_work",
        port=8099,
        dry_run=False,  # Not dry-run to test restart logic
        current_cycle=11,
        status=status,
    )
    
    # Should not backoff (cycle 11 - last_restart 9 = 2 >= 2)
    # But will fail to start (no actual process), so alive=False, but no backoff
    assert result2.get("backoff") is not True, "Should not backoff when cycle - last_restart >= 2"
