"""Test roadmap dependencies handling."""

from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.roadmap_seeder import seed_roadmap_items, _is_item_done


def test_roadmap_dependencies(tmp_path: Path) -> None:
    """Test that roadmap seeder respects depends_on."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    
    repo_root.mkdir()
    work_root.mkdir(parents=True)
    queue_root.mkdir()
    (queue_root / "backlog").mkdir()
    (queue_root / "done").mkdir()
    
    # Create roadmap with dependencies
    roadmaps_dir = repo_root / "roadmaps"
    roadmaps_dir.mkdir()
    roadmap_path = roadmaps_dir / "roadmap_v3.json"
    roadmap_content = {
        "version": 3,
        "items": [
            {
                "id": "item-001",
                "goal": "First item",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "depends_on": [],
                "tags": ["roadmap"],
            },
            {
                "id": "item-002",
                "goal": "Second item depends on first",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "depends_on": ["item-001"],
                "tags": ["roadmap"],
            },
            {
                "id": "item-003",
                "goal": "Third item depends on second",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "depends_on": ["item-002"],
                "tags": ["roadmap"],
            },
        ]
    }
    roadmap_path.write_text(
        json.dumps(roadmap_content, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8"
    )
    
    # First run: should create only item-001 (no dependencies)
    res1 = seed_roadmap_items(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        roadmap_path=roadmap_path,
        max_items=10,
    )
    assert res1["created"] == 1, "Should create only item-001"
    assert "item-001" in str(res1["backlog_files"][0])
    
    # Mark item-001 as done via done marker
    done_marker_dir = work_root / ".aurion" / "status" / "done"
    done_marker_dir.mkdir(parents=True, exist_ok=True)
    (done_marker_dir / "item-001.json").write_text(
        json.dumps({"id": "item-001", "done": True}, sort_keys=True),
        encoding="utf-8"
    )
    
    # Second run: should create item-002 (depends_on item-001 is done)
    res2 = seed_roadmap_items(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        roadmap_path=roadmap_path,
        max_items=10,
    )
    assert res2["created"] == 1, "Should create item-002"
    assert "item-002" in str(res2["backlog_files"][0])
    
    # Mark item-002 as done
    (done_marker_dir / "item-002.json").write_text(
        json.dumps({"id": "item-002", "done": True}, sort_keys=True),
        encoding="utf-8"
    )
    
    # Third run: should create item-003 (depends_on item-002 is done)
    res3 = seed_roadmap_items(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        roadmap_path=roadmap_path,
        max_items=10,
    )
    assert res3["created"] == 1, "Should create item-003"
    assert "item-003" in str(res3["backlog_files"][0])


def test_roadmap_dependencies_skips_unmet(tmp_path: Path) -> None:
    """Test that items with unmet dependencies are skipped."""
    repo_root = tmp_path / "repo"
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    
    repo_root.mkdir()
    work_root.mkdir(parents=True)
    queue_root.mkdir()
    (queue_root / "backlog").mkdir()
    
    # Create roadmap with unmet dependency
    roadmaps_dir = repo_root / "roadmaps"
    roadmaps_dir.mkdir()
    roadmap_path = roadmaps_dir / "roadmap_v3.json"
    roadmap_content = {
        "version": 3,
        "items": [
            {
                "id": "item-001",
                "goal": "First item",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "depends_on": [],
                "tags": ["roadmap"],
            },
            {
                "id": "item-002",
                "goal": "Depends on non-existent item",
                "scope": ["test/"],
                "forbidden": [],
                "required_tests": ["core_smoke"],
                "success_criteria": ["test_suite_pass"],
                "depends_on": ["non-existent"],
                "tags": ["roadmap"],
            },
        ]
    }
    roadmap_path.write_text(
        json.dumps(roadmap_content, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8"
    )
    
    # Should create only item-001 (item-002 has unmet dependency)
    res = seed_roadmap_items(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        roadmap_path=roadmap_path,
        max_items=10,
    )
    assert res["created"] == 1, "Should create only item-001"
    assert "item-001" in str(res["backlog_files"][0])
