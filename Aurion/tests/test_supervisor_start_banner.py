"""Test supervisor start banner in logs (ROI 2)."""

from __future__ import annotations

from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import main


@pytest.mark.smoke
def test_supervisor_start_banner(tmp_path: Path) -> None:
    """Test that supervisor writes start banner to supervisor.log."""
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    work_root.mkdir()
    queue_root.mkdir()
    
    # Run supervisor in dry-run mode for 1 cycle
    argv = [
        "--repo-root", str(tmp_path),
        "--work-root", str(work_root),
        "--queue-root", str(queue_root),
        "--enable", "roadmap",
        "--mode", "dev",
        "--max-cycles", "1",
        "--max-oracle-calls-total", "100",
        "--max-failed-items-per-cycle", "5",
        "--max-consecutive-no-progress-cycles", "10",
        "--max-oracle-timeouts-total", "20",
        "--oracle-timeout-seconds", "120",
        "--budget-oracle-calls-per-cycle", "3",
        "--stop-on-archive-error",
        "--dry-run",
    ]
    
    result = main(argv)
    
    # Verify supervisor.log exists and contains start banner
    log_path = work_root / ".aurion" / "logs" / "supervisor.log"
    assert log_path.exists(), "supervisor.log should exist"
    
    log_content = log_path.read_text(encoding="utf-8")
    
    # Verify banner content
    assert "SUPERVISOR START" in log_content
    assert f"repo_root: {tmp_path}" in log_content
    assert f"work_root: {work_root}" in log_content
    assert f"queue_root: {queue_root}" in log_content
    # enabled_modules can be sorted list, check for roadmap in it
    assert "enabled_modules:" in log_content
    assert "roadmap" in log_content
    assert "mode: dev" in log_content
    assert "--max-oracle-calls-total: 100" in log_content
    assert "--max-failed-items-per-cycle: 5" in log_content
    assert "--max-consecutive-no-progress-cycles: 10" in log_content
    assert "--max-oracle-timeouts-total: 20" in log_content
    assert "--oracle-timeout-seconds: 120" in log_content
    assert "--budget-oracle-calls-per-cycle: 3" in log_content
    # stop-on-archive-error can be True or False depending on flag
    assert "--stop-on-archive-error:" in log_content
