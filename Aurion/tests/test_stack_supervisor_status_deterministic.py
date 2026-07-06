"""Tests for stack supervisor status determinism."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _count_queue_items, _load_status, _save_status


@pytest.mark.smoke
def test_stack_supervisor_status_deterministic(tmp_path: Path) -> None:
    """Test that supervisor status JSON has deterministic keys and expected fields."""
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    work_root.mkdir(parents=True)
    queue_root.mkdir(parents=True)
    
    # Create queue structure
    (queue_root / "backlog").mkdir()
    (queue_root / "done").mkdir()
    (queue_root / "failed").mkdir()
    (queue_root / "no_progress").mkdir()
    
    # Create some test items
    (queue_root / "backlog" / "item1.json").write_text('{"goal": "test1"}', encoding="utf-8")
    (queue_root / "done" / "item2.json").write_text('{"goal": "test2"}', encoding="utf-8")
    
    # Create status path
    status_path = work_root / ".aurion" / "status" / "stack_status.json"
    status_path.parent.mkdir(parents=True)
    
    # Create initial status
    initial_status = {
        "cycle": 0,
        "counts": {"backlog": 0, "done": 0, "failed": 0, "no_progress": 0},
        "oracle": {"calls": 0, "errors": 0},
        "roadmap": {"done_tasks": 0, "total_tasks": 0},
        "run_ids": [],
        "crash_count": {},
        "last_error": {},
    }
    _save_status(status_path, initial_status)
    
    # Load and verify
    loaded = _load_status(status_path)
    assert loaded["cycle"] == 0
    assert "counts" in loaded
    assert "oracle" in loaded
    assert "roadmap" in loaded
    assert "run_ids" in loaded
    
    # Update counts
    loaded["counts"] = _count_queue_items(queue_root)
    loaded["cycle"] = 1
    _save_status(status_path, loaded)
    
    # Verify saved status is deterministic (sort_keys=True)
    saved_text = status_path.read_text(encoding="utf-8")
    saved_obj = json.loads(saved_text)
    
    # Verify keys are sorted (deterministic)
    keys_list = list(saved_obj.keys())
    assert keys_list == sorted(keys_list), "Status JSON keys must be sorted (deterministic)"
    
    # Verify expected fields
    assert saved_obj["cycle"] == 1
    assert saved_obj["counts"]["backlog"] == 1
    assert saved_obj["counts"]["done"] == 1
    assert saved_obj["counts"]["failed"] == 0
    assert saved_obj["counts"]["no_progress"] == 0
    
    # Verify separators are (",", ":") (compact, deterministic)
    assert "," in saved_text
    assert ": " not in saved_text  # No space after colon (compact format)
