"""Test that server_boot accepts budget overrides (PART 4.1)."""

import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from aurion.tools.server_boot import main


def test_server_boot_accepts_budget_overrides():
    """Test that server_boot accepts and uses budget overrides."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        work_root.mkdir(parents=True, exist_ok=True)
        
        # Mock subprocess.run to capture command
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            
            # Call server_boot with overrides
            argv = [
                "--work-root", str(work_root),
                "--queue-root", str(work_root / "queue"),
                "--enable", "studio", "game", "organism", "roadmap",
                "--max-failed-items-per-cycle", "50",
                "--max-oracle-calls-total", "100",
                "--max-oracle-timeouts-total", "30",
                "--budget-oracle-calls-per-cycle", "5",
                "--oracle-timeout-seconds", "240",
                "--max-cycles", "10",
                "--mode", "prod",
                "--dry-run",
            ]
            
            result = main(argv)
            
            # Verify subprocess.run was called
            assert mock_run.called, "subprocess.run should be called"
            
            # Get command arguments
            call_args = mock_run.call_args[0][0]
            
            # Verify overrides are in command
            assert "--max-failed-items-per-cycle" in call_args
            assert call_args[call_args.index("--max-failed-items-per-cycle") + 1] == "50"
            
            assert "--max-oracle-calls-total" in call_args
            assert call_args[call_args.index("--max-oracle-calls-total") + 1] == "100"
            
            assert "--max-oracle-timeouts-total" in call_args
            assert call_args[call_args.index("--max-oracle-timeouts-total") + 1] == "30"
            
            assert "--budget-oracle-calls-per-cycle" in call_args
            assert call_args[call_args.index("--budget-oracle-calls-per-cycle") + 1] == "5"
            
            assert "--oracle-timeout-seconds" in call_args
            assert call_args[call_args.index("--oracle-timeout-seconds") + 1] == "240"
            
            assert "--max-cycles" in call_args
            assert call_args[call_args.index("--max-cycles") + 1] == "10"
            
            assert "--mode" in call_args
            assert call_args[call_args.index("--mode") + 1] == "prod"


def test_server_boot_uses_safe_defaults_when_no_overrides():
    """Test that server_boot uses safe defaults when no overrides provided."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        work_root.mkdir(parents=True, exist_ok=True)
        
        # Mock subprocess.run
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            
            # Call server_boot without overrides
            argv = [
                "--work-root", str(work_root),
                "--queue-root", str(work_root / "queue"),
                "--enable", "studio", "game", "organism", "roadmap",
                "--dry-run",
            ]
            
            result = main(argv)
            
            # Get command arguments
            call_args = mock_run.call_args[0][0]
            
            # Verify safe defaults are used
            assert "--max-failed-items-per-cycle" in call_args
            assert call_args[call_args.index("--max-failed-items-per-cycle") + 1] == "5"  # Safe default
            
            assert "--max-oracle-calls-total" in call_args
            assert call_args[call_args.index("--max-oracle-calls-total") + 1] == "50"  # Safe default
