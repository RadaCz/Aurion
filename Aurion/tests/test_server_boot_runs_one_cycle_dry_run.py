"""Test server_boot runs one cycle in dry-run mode (A2)."""

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from aurion.tools.server_boot import _get_safe_budgets, main


def test_server_boot_runs_one_cycle_dry_run():
    """Test that server_boot runs supervisor for one cycle in dry-run mode."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        work_root.mkdir(parents=True)
        queue_root.mkdir(parents=True)
        (queue_root / "backlog").mkdir()
        (queue_root / "done").mkdir()
        (queue_root / "failed").mkdir()
        
        # Mock subprocess.run to capture supervisor call
        supervisor_called = {"called": False, "args": None}
        
        def mock_subprocess_run(cmd, **kwargs):
            if "stack_supervisor" in str(cmd):
                supervisor_called["called"] = True
                supervisor_called["args"] = cmd
                # Return success
                mock_result = MagicMock()
                mock_result.returncode = 0
                return mock_result
            # For other subprocess calls, use real subprocess
            import subprocess
            return subprocess.run(cmd, **kwargs)
        
        with patch("aurion.tools.server_boot.subprocess.run", side_effect=mock_subprocess_run):
            # Run server_boot with dry-run and 1 cycle
            argv = [
                "--work-root", str(work_root),
                "--queue-root", str(queue_root),
                "--cycles", "1",
                "--dry-run",
                "--no-clean",  # Skip clean boot for test
            ]
            
            result = main(argv)
            
            # Should complete successfully
            assert result == 0
            
            # Verify supervisor was called
            assert supervisor_called["called"], "Supervisor should be called"
            
            # Verify supervisor command includes safe budgets
            cmd_str = " ".join(str(x) for x in supervisor_called["args"])
            budgets = _get_safe_budgets()
            
            assert f"--max-oracle-calls-total {budgets['max_oracle_calls_total']}" in cmd_str
            assert f"--max-failed-items-per-cycle {budgets['max_failed_items_per_cycle']}" in cmd_str
            assert f"--max-consecutive-no-progress-cycles {budgets['max_consecutive_no_progress_cycles']}" in cmd_str
            assert f"--max-oracle-timeouts-total {budgets['max_oracle_timeouts_total']}" in cmd_str
            assert f"--budget-oracle-calls-per-cycle {budgets['budget_oracle_calls_per_cycle']}" in cmd_str
            assert f"--oracle-timeout-seconds {budgets['oracle_timeout_seconds']}" in cmd_str
            assert "--dry-run" in cmd_str
            assert "--max-cycles 1" in cmd_str


def test_server_boot_safe_budgets():
    """Test that safe budgets are reasonable for MVP 1.0."""
    budgets = _get_safe_budgets()
    
    # Verify all required budget keys exist
    required_keys = [
        "max_oracle_calls_total",
        "max_failed_items_per_cycle",
        "max_consecutive_no_progress_cycles",
        "max_oracle_timeouts_total",
        "budget_oracle_calls_per_cycle",
        "oracle_timeout_seconds",
    ]
    
    for key in required_keys:
        assert key in budgets, f"Missing budget key: {key}"
        assert isinstance(budgets[key], int), f"Budget {key} must be int"
        assert budgets[key] > 0, f"Budget {key} must be positive"
    
    # Verify reasonable limits
    assert budgets["max_oracle_calls_total"] <= 100, "Oracle calls total should be reasonable"
    assert budgets["max_failed_items_per_cycle"] <= 10, "Failed items per cycle should be reasonable"
    assert budgets["max_consecutive_no_progress_cycles"] <= 20, "No progress cycles should be reasonable"
    assert budgets["oracle_timeout_seconds"] >= 60 and budgets["oracle_timeout_seconds"] <= 600, "Timeout should be 60-600s"
