"""Test supervisor budgets and stop reasons."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _get_archive_error_count, _load_status, _save_status


@pytest.mark.smoke
def test_supervisor_budgets_stop_reason(tmp_path: Path) -> None:
    """Test that supervisor tracks budgets and stop reasons."""
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    status_path = work_root / ".aurion" / "status" / "stack_status.json"
    status_path.parent.mkdir(parents=True)
    
    # Create status with budgets
    status = {
        "cycle": 1,
        "counts": {"backlog": 5, "done": 0, "failed": 3, "no_progress": 2},
        "oracle": {"calls": 10, "errors": 0},
        "roadmap": {"done_tasks": 0, "total_tasks": 90},
        "run_ids": [],
        "crash_count": {},
        "last_error": {},
        "stop_reason": None,
        "budgets": {
            "oracle_calls_total": 10,
            "failed_items_this_cycle": 3,
            "consecutive_no_progress_cycles": 2,
            "archive_errors": 0,
        },
    }
    _save_status(status_path, status)
    
    # Load and verify
    loaded = _load_status(status_path)
    assert "budgets" in loaded
    assert loaded["budgets"]["oracle_calls_total"] == 10
    assert loaded["budgets"]["failed_items_this_cycle"] == 3
    assert loaded["budgets"]["consecutive_no_progress_cycles"] == 2
    assert loaded["stop_reason"] is None
    
    # Test stop reason
    loaded["stop_reason"] = "BUDGET_ORACLE_CALLS_TOTAL_EXCEEDED"
    loaded["status"] = "STOPPED"
    _save_status(status_path, loaded)
    
    reloaded = _load_status(status_path)
    assert reloaded["stop_reason"] == "BUDGET_ORACLE_CALLS_TOTAL_EXCEEDED"
    assert reloaded["status"] == "STOPPED"


def test_get_archive_error_count(tmp_path: Path) -> None:
    """Test that archive error count is tracked."""
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    audit_path = work_root / ".aurion" / "logs" / "supervisor_audit.jsonl"
    audit_path.parent.mkdir(parents=True)
    
    # Write audit events
    events = [
        {"event_type": "ARCHIVE_ERROR", "file": "test1.json", "error": "test"},
        {"event_type": "ARCHIVE_BENIGN_RACE", "file": "test2.json"},
        {"event_type": "ARCHIVE_ERROR", "file": "test3.json", "error": "test2"},
    ]
    with audit_path.open("w", encoding="utf-8") as f:
        for event in events:
            f.write(json.dumps(event, sort_keys=True) + "\n")
    
    # Count errors
    error_count = _get_archive_error_count(work_root)
    assert error_count == 2, "Should count 2 ARCHIVE_ERROR events"
