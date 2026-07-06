"""Test supervisor no progress fingerprint (Fix 2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _compute_progress_fingerprint, _load_status, _save_status


@pytest.mark.smoke
def test_supervisor_no_progress_fingerprint(tmp_path: Path) -> None:
    """Test that fingerprint detects progress changes."""
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    work_root.mkdir(parents=True)
    queue_root.mkdir(parents=True)
    
    (queue_root / "backlog").mkdir()
    (queue_root / "done").mkdir()
    (queue_root / "failed").mkdir()
    
    status_path = work_root / ".aurion" / "status" / "stack_status.json"
    status_path.parent.mkdir(parents=True)
    
    # Cycle 1: initial state
    fp1 = _compute_progress_fingerprint(queue_root, work_root)
    
    status1 = {
        "cycle": 1,
        "counts": {"backlog": 1, "done": 0, "failed": 0, "no_progress": 0},
        "oracle": {"calls": 0, "errors": 0},
        "roadmap": {"done_tasks": 0, "total_tasks": 90},
        "run_ids": [],
        "crash_count": {},
        "last_error": {},
        "stop_reason": None,
        "budgets": {
            "oracle_calls_total": 0,
            "oracle_calls_this_cycle": 0,
            "failed_items_this_cycle": 0,
            "consecutive_no_progress_cycles": 0,
            "archive_errors": 0,
        },
        "prev_counts": {"backlog": 0, "done": 0, "failed": 0, "no_progress": 0},
        "prev_oracle": {"calls": 0, "errors": 0},
        "progress": {"last_fingerprint": None},
    }
    status1["progress"]["last_fingerprint"] = fp1
    _save_status(status_path, status1)
    
    # Cycle 2: no change (same fingerprint)
    fp2 = _compute_progress_fingerprint(queue_root, work_root)
    assert fp2 == fp1, "Fingerprint should be same if no changes"
    
    status2 = _load_status(status_path)
    status2["cycle"] = 2
    status2["progress"]["last_fingerprint"] = fp2
    # Simulate no progress detection
    if fp2 == status2["progress"].get("last_fingerprint"):
        status2["budgets"]["consecutive_no_progress_cycles"] = status2["budgets"].get("consecutive_no_progress_cycles", 0) + 1
    _save_status(status_path, status2)
    
    assert status2["budgets"]["consecutive_no_progress_cycles"] == 1
    
    # Cycle 3: progress (add done marker)
    (work_root / ".aurion" / "status" / "done").mkdir(parents=True)
    (work_root / ".aurion" / "status" / "done" / "ops-0001.json").write_text('{"id": "ops-0001"}', encoding="utf-8")
    
    fp3 = _compute_progress_fingerprint(queue_root, work_root)
    assert fp3 != fp2, "Fingerprint should change when done marker added"
    
    status3 = _load_status(status_path)
    status3["cycle"] = 3
    # Simulate progress detection
    if fp3 != status3["progress"].get("last_fingerprint"):
        status3["budgets"]["consecutive_no_progress_cycles"] = 0
        status3["progress"]["last_fingerprint"] = fp3
    _save_status(status_path, status3)
    
    assert status3["budgets"]["consecutive_no_progress_cycles"] == 0, "Counter should reset on progress"
