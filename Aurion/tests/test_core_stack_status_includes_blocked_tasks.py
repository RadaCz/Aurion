"""Test that stack_status includes blocked_tasks (PART 3.3)."""

import json
import tempfile
from pathlib import Path

import pytest

from aurion.tools.stack_supervisor import _get_roadmap_progress


def test_stack_status_includes_blocked_tasks():
    """Test that _get_roadmap_progress includes blocked_tasks."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        
        work_root.mkdir()
        queue_root.mkdir()
        
        # Create roadmap state
        roadmap_state_path = work_root / ".aurion" / "status" / "roadmap_state.json"
        roadmap_state_path.parent.mkdir(parents=True, exist_ok=True)
        roadmap_state = {
            "done_items": ["item1", "item2"],
            "all_items": ["item1", "item2", "item3", "item4"],
        }
        roadmap_state_path.write_text(json.dumps(roadmap_state, sort_keys=True), encoding="utf-8")
        
        # Create failed markers (blocked tasks)
        failed_markers_dir = work_root / ".aurion" / "status" / "failed"
        failed_markers_dir.mkdir(parents=True, exist_ok=True)
        (failed_markers_dir / "item3.json").write_text('{"id": "item3", "verdict": "INVALID"}', encoding="utf-8")
        (failed_markers_dir / "item4.json").write_text('{"id": "item4", "verdict": "POLICY_REJECT"}', encoding="utf-8")
        
        # Get roadmap progress
        progress = _get_roadmap_progress(work_root=work_root, queue_root=queue_root)
        
        # Verify blocked_tasks
        assert progress.get("blocked_tasks") == 2, "Should count 2 blocked tasks"
        assert "blocked_ids_sample" in progress, "Should have blocked_ids_sample"
        blocked_ids = progress.get("blocked_ids_sample", [])
        assert len(blocked_ids) == 2, "Should have 2 blocked IDs in sample"
        assert "item3" in blocked_ids, "Should include item3"
        assert "item4" in blocked_ids, "Should include item4"
        assert blocked_ids == sorted(blocked_ids), "blocked_ids_sample should be sorted"
        
        # Verify other fields still work
        assert progress.get("done_tasks") == 2
        assert progress.get("total_tasks") == 4
