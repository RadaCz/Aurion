"""Test RUN_NIGHTLY_SAFE dry-run plan (E2)."""

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from aurion.tools.server_boot import main, _get_safe_budgets


def test_nightly_safe_dry_run_plan():
    """Test that nightly safe run creates report and doesn't call network."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        work_root.mkdir(parents=True)
        queue_root.mkdir(parents=True)
        (queue_root / "backlog").mkdir()
        (queue_root / "done").mkdir()
        (queue_root / "failed").mkdir()
        
        # Mock subprocess.run to verify it's called with correct args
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
            # Run server_boot with dry-run and 20 cycles
            argv = [
                "--work-root", str(work_root),
                "--queue-root", str(queue_root),
                "--cycles", "20",
                "--dry-run",
                "--clean",
            ]
            
            result = main(argv)
            
            # Should complete successfully
            assert result == 0
            
            # Verify nightly report was created
            report_path = work_root / ".aurion" / "logs" / "nightly_report.json"
            assert report_path.exists(), "Nightly report should be created"
            
            # Verify report content
            with open(report_path, "r", encoding="utf-8") as f:
                report = json.load(f)
            
            assert report["schema"] == "nightly_report_v1"
            assert report["cycles"] == 20
            assert "budgets" in report
            assert "enabled" in report
            assert report["clean_boot"] is True
            
            # Verify budgets are safe
            budgets = report["budgets"]
            safe_budgets = _get_safe_budgets()
            assert budgets == safe_budgets, "Report should contain safe budgets"
            
            # Verify supervisor was called with dry-run
            assert supervisor_called["called"], "Supervisor should be called"
            cmd_str = " ".join(str(x) for x in supervisor_called["args"])
            assert "--dry-run" in cmd_str, "Supervisor should be called with --dry-run"
            assert "--max-cycles 20" in cmd_str, "Supervisor should be called with --max-cycles 20"


def test_nightly_safe_no_network_calls():
    """Test that dry-run doesn't make network calls."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        work_root.mkdir(parents=True)
        queue_root.mkdir(parents=True)
        (queue_root / "backlog").mkdir()
        (queue_root / "done").mkdir()
        (queue_root / "failed").mkdir()
        
        # Mock urllib/requests to verify no network calls
        network_called = {"called": False}
        
        def mock_urlopen(*args, **kwargs):
            network_called["called"] = True
            raise AssertionError("Network call should not be made in dry-run")
        
        with patch("aurion.tools.server_boot.subprocess.run") as mock_subprocess:
            mock_subprocess.return_value = MagicMock(returncode=0)
            
            with patch("urllib.request.urlopen", side_effect=mock_urlopen):
                # Run server_boot with dry-run
                argv = [
                    "--work-root", str(work_root),
                    "--queue-root", str(queue_root),
                    "--cycles", "1",
                    "--dry-run",
                ]
                
                result = main(argv)
                
                # Should complete successfully
                assert result == 0
                
                # Verify no network calls were made
                assert not network_called["called"], "No network calls should be made in dry-run"
