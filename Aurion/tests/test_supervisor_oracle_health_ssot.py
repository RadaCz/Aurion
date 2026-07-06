"""Test supervisor oracle health SSOT metrics (ROI 1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _get_oracle_counters, _load_status


@pytest.mark.smoke
def test_supervisor_oracle_health_ssot(tmp_path: Path) -> None:
    """Test that stack_status.json includes oracle health metrics."""
    work_root = tmp_path / "work"
    work_root.mkdir()
    
    # Create oracle structure
    oracle_root = work_root / ".aurion" / "oracle"
    audit_path = oracle_root / "audit.jsonl"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Create audit events
    audit_events = [
        {"event_type": "ORACLE_CACHE_HIT", "request_id": "req1"},
        {"event_type": "ORACLE_CACHE_HIT", "request_id": "req2"},
        {"event_type": "ORACLE_ERROR", "request_id": "req3"},
        {"event_type": "ORACLE_TIMEOUT_EXHAUSTED", "request_id": "req4"},
    ]
    
    with open(audit_path, "w", encoding="utf-8", newline="\n") as f:
        for event in audit_events:
            f.write(json.dumps(event, sort_keys=True) + "\n")
    
    # Create timeout markers
    timeouts_dir = oracle_root / "timeouts"
    timeouts_dir.mkdir(parents=True, exist_ok=True)
    timeout1 = timeouts_dir / "hash1.json"
    timeout1.write_text(json.dumps({"timeouts": 3, "last_stage": "call"}, sort_keys=True), encoding="utf-8")
    timeout2 = timeouts_dir / "hash2.json"
    timeout2.write_text(json.dumps({"timeouts": 2, "last_stage": "call"}, sort_keys=True), encoding="utf-8")
    
    # Get oracle counters
    counters = _get_oracle_counters(work_root)
    
    # Verify all health metrics
    assert "calls" in counters
    assert "errors" in counters
    assert "timeouts_total" in counters
    assert counters["timeouts_total"] == 5, "Should sum timeouts from all markers (3+2=5)"
    assert "cache_hits_total" in counters
    assert counters["cache_hits_total"] == 2, "Should count ORACLE_CACHE_HIT events"
    assert "timeout_exhausted_total" in counters
    assert counters["timeout_exhausted_total"] == 1, "Should count ORACLE_TIMEOUT_EXHAUSTED events"
    
    # Verify _load_status includes oracle health
    status_path = work_root / ".aurion" / "status" / "stack_status.json"
    status = _load_status(status_path)
    
    assert "oracle" in status
    oracle = status["oracle"]
    assert "timeouts_total" in oracle
    assert "cache_hits_total" in oracle
    assert "timeout_exhausted_total" in oracle
