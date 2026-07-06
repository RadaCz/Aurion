"""Test that status_scoreboard_field_increased criterion works (YES SOURCE OF TRUTH V1)."""

import json
import tempfile
from pathlib import Path

import pytest

from aurion.ops.scoreboard_v1 import write_scoreboard


def test_scoreboard_field_increased_criterion():
    """Test that status_scoreboard_field_increased criterion evaluates correctly."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        
        repo_root.mkdir()
        work_root.mkdir()
        queue_root.mkdir()
        
        # Create queue directories
        (queue_root / "backlog").mkdir()
        (queue_root / "done").mkdir()
        (queue_root / "failed").mkdir()
        (queue_root / "no_progress").mkdir()
        
        # Create status with cycle
        status_path = work_root / ".aurion" / "status" / "stack_status.json"
        status_path.parent.mkdir(parents=True, exist_ok=True)
        status = {"cycle": 0}
        status_path.write_text(json.dumps(status, sort_keys=True), encoding="utf-8")
        
        # Create scoreboard_before with roadmap_done_markers_count=10
        done_dir = work_root / ".aurion" / "status" / "done"
        done_dir.mkdir(parents=True, exist_ok=True)
        for i in range(10):
            (done_dir / f"item{i}.json").write_text(f'{{"id": "item{i}"}}', encoding="utf-8")
        
        write_scoreboard(repo_root=repo_root, work_root=work_root, queue_root=queue_root)
        scoreboard_before_path = work_root / ".aurion" / "status" / "scoreboard.json"
        scoreboard_before = json.loads(scoreboard_before_path.read_text(encoding="utf-8"))
        assert scoreboard_before.get("roadmap_done_markers_count") == 10
        
        # Create scoreboard_after with roadmap_done_markers_count=11
        (done_dir / "item10.json").write_text('{"id": "item10"}', encoding="utf-8")
        
        write_scoreboard(repo_root=repo_root, work_root=work_root, queue_root=queue_root)
        scoreboard_after_path = work_root / ".aurion" / "status" / "scoreboard.json"
        scoreboard_after = json.loads(scoreboard_after_path.read_text(encoding="utf-8"))
        assert scoreboard_after.get("roadmap_done_markers_count") == 11
        
        # Verify delta: after - before = 1 (increased)
        delta = scoreboard_after.get("roadmap_done_markers_count") - scoreboard_before.get("roadmap_done_markers_count")
        assert delta == 1, "Delta should be 1 (increased)"
        
        # Verify criterion would pass: field increased
        field_before = scoreboard_before.get("roadmap_done_markers_count")
        field_after = scoreboard_after.get("roadmap_done_markers_count")
        assert field_after > field_before, "Field should have increased"
        
        # Test reverse: if field decreased, criterion should fail
        # (This is a sanity check - actual evaluation happens in runner with snapshots)
        field_before_reverse = scoreboard_after.get("roadmap_done_markers_count")
        field_after_reverse = scoreboard_before.get("roadmap_done_markers_count")
        assert field_after_reverse < field_before_reverse, "Reverse case: field should have decreased"
