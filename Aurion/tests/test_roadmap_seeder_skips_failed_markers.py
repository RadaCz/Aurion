"""Test that roadmap_seeder skips items with failed markers (PART 3.2)."""

import json
import tempfile
from pathlib import Path

import pytest

from aurion.tools.roadmap_seeder import seed_roadmap_items


def test_roadmap_seeder_skips_failed_markers():
    """Test that seeder skips items with failed markers."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        
        repo_root.mkdir()
        work_root.mkdir()
        queue_root.mkdir()
        
        # Create roadmap with item
        roadmap_path = repo_root / "roadmaps" / "roadmap_v3.json"
        roadmap_path.parent.mkdir(parents=True, exist_ok=True)
        roadmap = {
            "version": 3,
            "items": [{
                "id": "test-failed-001",
                "bucket": "ops",
                "goal": "Test failed marker skip",
                "scope": ["tests/"],
                "risk_level": "LOW",
                "success_criteria": ["test_suite_pass"],
                "tags": ["roadmap", "test"],
            }],
        }
        roadmap_path.write_text(json.dumps(roadmap, sort_keys=True), encoding="utf-8")
        
        # Create failed marker for this item
        failed_marker_dir = work_root / ".aurion" / "status" / "failed"
        failed_marker_dir.mkdir(parents=True, exist_ok=True)
        failed_marker = {
            "id": "test-failed-001",
            "verdict": "INVALID",
            "gate_errors": ["goal: required non-empty string"],
        }
        (failed_marker_dir / "test-failed-001.json").write_text(
            json.dumps(failed_marker, sort_keys=True), encoding="utf-8"
        )
        
        # Seed (should skip item with failed marker)
        result = seed_roadmap_items(
            repo_root=repo_root,
            work_root=work_root,
            queue_root=queue_root,
            roadmap_path=roadmap_path,
            max_items=5,
        )
        
        assert result.get("created") == 0, "Should not create item with failed marker"
        assert result.get("skipped") == 1, "Should skip item with failed marker"
        
        # Verify no backlog file created
        backlog_dir = queue_root / "backlog"
        backlog_files = list(backlog_dir.glob("roadmap_test-failed-001_*.json"))
        assert len(backlog_files) == 0, "Should not create backlog file for failed item"
