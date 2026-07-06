"""Test that failed_items_this_cycle uses delta (counts_after - counts_before), not total.

A1: Fix budget baseline - preexisting failed files should not trigger per-cycle budget.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from aurion.tools.stack_supervisor import _count_queue_items, main


def test_supervisor_failed_delta_not_total():
    """Test that preexisting 30 failed files don't trigger per-cycle budget on cycle 1."""
    with tempfile.TemporaryDirectory() as tmpdir:
        queue_root = Path(tmpdir) / "queue"
        work_root = Path(tmpdir) / "work"
        queue_root.mkdir(parents=True)
        work_root.mkdir(parents=True)
        
        # Create preexisting failed files (30 files)
        failed_dir = queue_root / "failed"
        failed_dir.mkdir(parents=True)
        for i in range(30):
            failed_file = failed_dir / f"failed_{i:03d}.json"
            failed_file.write_text(json.dumps({"goal": f"Failed item {i}"}), encoding="utf-8")
        
        # Create empty backlog and done
        (queue_root / "backlog").mkdir()
        (queue_root / "done").mkdir()
        
        # Create status file with prev_counts
        status_dir = work_root / ".aurion" / "status"
        status_dir.mkdir(parents=True)
        status_file = status_dir / "stack_status.json"
        status_file.write_text(
            json.dumps({
                "cycle": 0,
                "counts": {"backlog": 0, "done": 0, "failed": 30, "no_progress": 0},
                "prev_counts": {"backlog": 0, "done": 0, "failed": 30, "no_progress": 0},
                "oracle": {"calls": 0, "errors": 0, "timeouts_total": 0, "cache_hits_total": 0, "timeout_exhausted_total": 0},
                "roadmap": {"done_tasks": 0, "total_tasks": 0},
                "budgets": {
                    "oracle_calls_total": 0,
                    "oracle_calls_this_cycle": 0,
                    "failed_items_this_cycle": 0,
                    "consecutive_no_progress_cycles": 0,
                    "archive_errors": 0,
                },
                "prev_oracle": {"calls": 0, "errors": 0},
                "progress": {"last_fingerprint": None},
            }, sort_keys=True),
            encoding="utf-8",
        )
        
        # Mock organism to not create new failed items
        with patch("aurion.tools.stack_supervisor._run_organism") as mock_organism:
            mock_organism.return_value = {"success": True, "returncode": 0}
            
            # Mock other subprocess starts
            with patch("aurion.tools.stack_supervisor._start_studio_subprocess") as mock_studio:
                mock_studio.return_value = {"pid": None, "alive": False}
            with patch("aurion.tools.stack_supervisor._start_game_ticker_subprocess") as mock_game:
                mock_game.return_value = {"pid": None, "alive": False}
            with patch("aurion.tools.stack_supervisor._run_roadmap_seeder") as mock_roadmap:
                mock_roadmap.return_value = {"created": 0}
            with patch("aurion.tools.stack_supervisor._archive_oracle_files"):
                with patch("aurion.tools.stack_supervisor._get_oracle_counters") as mock_oracle:
                    mock_oracle.return_value = {"calls": 0, "errors": 0, "timeouts_total": 0, "cache_hits_total": 0, "timeout_exhausted_total": 0}
                with patch("aurion.tools.stack_supervisor._get_roadmap_progress") as mock_roadmap_progress:
                    mock_roadmap_progress.return_value = {"done_tasks": 0, "total_tasks": 0}
                with patch("aurion.tools.stack_supervisor._get_recent_run_ids") as mock_run_ids:
                    mock_run_ids.return_value = []
                with patch("aurion.tools.stack_supervisor._get_oracle_timeouts_total") as mock_timeouts:
                    mock_timeouts.return_value = 0
                with patch("aurion.tools.stack_supervisor._get_archive_error_count") as mock_archive:
                    mock_archive.return_value = 0
                with patch("aurion.tools.stack_supervisor._compute_progress_fingerprint") as mock_fp:
                    mock_fp.return_value = "test_fp"
                with patch("aurion.tools.stack_supervisor._check_process_health") as mock_health:
                    mock_health.return_value = {"pid": None, "alive": False}
                
                # Run supervisor with --max-failed-items-per-cycle=5 (should NOT stop because delta=0)
                argv = [
                    "--queue-root", str(queue_root),
                    "--work-root", str(work_root),
                    "--enable", "organism",
                    "--mode", "dev",
                    "--max-cycles", "1",
                    "--max-failed-items-per-cycle", "5",
                    "--dry-run",
                ]
                
                result = main(argv)
                
                # Should complete cycle 1 without stopping (delta=0, not total=30)
                assert result == 0
                
                # Verify status was updated
                assert status_file.exists()
                status = json.loads(status_file.read_text(encoding="utf-8"))
                
                # Check that failed_items_this_cycle is 0 (delta, not total)
                budgets = status.get("budgets", {})
                failed_items_this_cycle = budgets.get("failed_items_this_cycle", -1)
                assert failed_items_this_cycle == 0, f"Expected failed_items_this_cycle=0 (delta), got {failed_items_this_cycle}"
                
                # Check that stop_reason is NOT set (because delta=0 < limit=5)
                assert status.get("stop_reason") is None, "Should not stop when delta=0 < limit=5"
                
                # Verify counts_before logic: counts_after should equal counts_before (no new failed items)
                counts_after = status.get("counts", {})
                assert counts_after.get("failed", 0) == 30, "Should still have 30 failed items (preexisting)"
                
                # Verify prev_counts was updated for next cycle
                prev_counts = status.get("prev_counts", {})
                assert prev_counts.get("failed", 0) == 30, "prev_counts should be updated to 30 for next cycle"
