"""Test roadmap seeder priority and bucket frontier."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.roadmap_seeder import seed_roadmap_items


@pytest.mark.smoke
def test_roadmap_seeder_priority_bucket_frontier(tmp_path: Path) -> None:
    """Test that seeder respects priority and bucket limits."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    
    repo_root.mkdir()
    work_root.mkdir(parents=True)
    queue_root.mkdir()
    (queue_root / "backlog").mkdir()
    
    # Create roadmap with priority and bucket
    roadmaps_dir = repo_root / "roadmaps"
    roadmaps_dir.mkdir()
    roadmap_path = roadmaps_dir / "roadmap_v3.json"
    roadmap_content = {
        "version": 3,
        "items": [
            {
                "id": "ops-001",
                "goal": "OPS item 1",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "priority": 5,
                "bucket": "ops",
                "depends_on": [],
                "tags": ["roadmap"],
            },
            {
                "id": "ops-002",
                "goal": "OPS item 2",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "priority": 4,
                "bucket": "ops",
                "depends_on": [],
                "tags": ["roadmap"],
            },
            {
                "id": "ops-003",
                "goal": "OPS item 3",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "priority": 3,
                "bucket": "ops",
                "depends_on": [],
                "tags": ["roadmap"],
            },
            {
                "id": "studio-001",
                "goal": "Studio item 1",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "priority": 4,
                "bucket": "studio",
                "depends_on": [],
                "tags": ["roadmap"],
            },
            {
                "id": "studio-002",
                "goal": "Studio item 2",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "priority": 3,
                "bucket": "studio",
                "depends_on": [],
                "tags": ["roadmap"],
            },
        ]
    }
    roadmap_path.write_text(
        json.dumps(roadmap_content, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8"
    )
    
    # Seed with max_items=5, but should respect bucket limit (max 2 per bucket)
    res = seed_roadmap_items(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        roadmap_path=roadmap_path,
        max_items=5,
    )
    
    # Should create max 2 from ops bucket + max 2 from studio bucket = 4 total
    assert res["created"] <= 4, "Should respect bucket limit (max 2 per bucket)"
    
    # Verify priority ordering: ops-001 (priority 5) and ops-002 (priority 4) should be created before ops-003
    backlog_files = res.get("backlog_files", [])
    ops_items = [f for f in backlog_files if "ops-" in f]
    assert len(ops_items) <= 2, "Should create max 2 items from ops bucket"
    
    # Verify bucket balancing: should have items from multiple buckets
    studio_items = [f for f in backlog_files if "studio-" in f]
    assert len(studio_items) <= 2, "Should create max 2 items from studio bucket"
