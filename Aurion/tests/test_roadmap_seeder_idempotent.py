"""Tests for roadmap seeder idempotence."""

from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.roadmap_seeder import seed_roadmap_items


def test_roadmap_seeder_idempotent(tmp_path: Path) -> None:
    """Test that roadmap seeder is idempotent (second run doesn't create duplicates)."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    
    repo_root.mkdir()
    work_root.mkdir()
    queue_root.mkdir()
    
    # Create roadmap file
    roadmaps_dir = repo_root / "roadmaps"
    roadmaps_dir.mkdir()
    roadmap_file = roadmaps_dir / "roadmap_v1.json"
    
    roadmap_data = {
        "version": 1,
        "items": [
            {
                "id": "test-0001",
                "goal": "TEST: Test item 1",
                "scope": ["test/"],
                "forbidden": ["aurion_core/"],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "risk_level": "LOW",
                "retries_max": 3,
                "tags": ["test", "roadmap"],
                "smoke": False,
            },
            {
                "id": "test-0002",
                "goal": "TEST: Test item 2",
                "scope": ["test/"],
                "forbidden": ["aurion_core/"],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "risk_level": "LOW",
                "retries_max": 3,
                "tags": ["test", "roadmap"],
                "smoke": False,
            },
        ],
    }
    roadmap_file.write_text(
        json.dumps(roadmap_data, sort_keys=True, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    
    # First seed run
    result1 = seed_roadmap_items(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        roadmap_path=roadmap_file,
        max_items=5,
    )
    
    assert result1["created"] == 2
    assert result1["skipped"] == 0
    assert len(result1["backlog_files"]) == 2
    
    # Verify files exist
    backlog_dir = queue_root / "backlog"
    backlog_files = sorted([p for p in backlog_dir.iterdir() if p.is_file() and p.name.startswith("roadmap_")], key=lambda p: p.name)
    assert len(backlog_files) == 2
    
    # Second seed run (should be idempotent)
    result2 = seed_roadmap_items(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        roadmap_path=roadmap_file,
        max_items=5,
    )
    
    assert result2["created"] == 0  # No new items created
    assert result2["skipped"] == 2  # Both items skipped (already exist)
    
    # Verify no duplicate files
    backlog_files_after = sorted([p for p in backlog_dir.iterdir() if p.is_file() and p.name.startswith("roadmap_")], key=lambda p: p.name)
    assert len(backlog_files_after) == 2  # Still only 2 files
    
    # Verify filenames match
    assert [f.name for f in backlog_files] == [f.name for f in backlog_files_after]
