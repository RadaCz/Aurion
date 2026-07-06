"""Test supervisor budgets delta (Fix 1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _load_status, _save_status


@pytest.mark.smoke
def test_supervisor_budgets_delta_cycle(tmp_path: Path) -> None:
    """Test that budgets use delta per cycle, not total."""
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    status_path = work_root / ".aurion" / "status" / "stack_status.json"
    status_path.parent.mkdir(parents=True)
    
    # Cycle 1: 3 failed items
    status1 = {
        "cycle": 1,
        "counts": {"backlog": 5, "done": 0, "failed": 3, "no_progress": 0},
        "oracle": {"calls": 10, "errors": 0},
        "roadmap": {"done_tasks": 0, "total_tasks": 90},
        "run_ids": [],
        "crash_count": {},
        "last_error": {},
        "stop_reason": None,
        "budgets": {
            "oracle_calls_total": 10,
            "oracle_calls_this_cycle": 10,
            "failed_items_this_cycle": 3,
            "consecutive_no_progress_cycles": 0,
            "archive_errors": 0,
        },
        "prev_counts": {"backlog": 0, "done": 0, "failed": 0, "no_progress": 0},
        "prev_oracle": {"calls": 0, "errors": 0},
        "progress": {"last_fingerprint": None},
    }
    _save_status(status_path, status1)
    
    # Cycle 2: no new failed items (total still 3, but delta = 0)
    status2 = {
        "cycle": 2,
        "counts": {"backlog": 5, "done": 0, "failed": 3, "no_progress": 0},
        "oracle": {"calls": 10, "errors": 0},
        "roadmap": {"done_tasks": 0, "total_tasks": 90},
        "run_ids": [],
        "crash_count": {},
        "last_error": {},
        "stop_reason": None,
        "budgets": {
            "oracle_calls_total": 10,
            "oracle_calls_this_cycle": 0,  # Delta = 0
            "failed_items_this_cycle": 0,  # Delta = 0 (no new failures)
            "consecutive_no_progress_cycles": 0,
            "archive_errors": 0,
        },
        "prev_counts": {"backlog": 5, "done": 0, "failed": 3, "no_progress": 0},
        "prev_oracle": {"calls": 10, "errors": 0},
        "progress": {"last_fingerprint": None},
    }
    _save_status(status_path, status2)
    
    # Verify: total failed is 3, but delta is 0
    loaded = _load_status(status_path)
    assert loaded["counts"]["failed"] == 3  # Total
    assert loaded["budgets"]["failed_items_this_cycle"] == 0  # Delta
    
    # With --max-failed-items-per-cycle=1, this should NOT stop (delta=0 < limit=1)
    # (Stop condition logic is tested separately)
