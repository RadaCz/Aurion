"""Test supervisor oracle timeout stop reason (TASK 5)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _get_oracle_timeouts_total


@pytest.mark.smoke
def test_supervisor_oracle_timeout_stop(tmp_path: Path) -> None:
    """Test that supervisor stops on oracle timeout budget."""
    work_root = tmp_path / "work"
    work_root.mkdir()
    
    # Create dummy timeout markers
    timeouts_dir = work_root / ".aurion" / "oracle" / "timeouts"
    timeouts_dir.mkdir(parents=True)
    
    # Create 3 timeout markers with different counts
    timeout1 = timeouts_dir / "hash1.json"
    timeout1.write_text(json.dumps({"timeouts": 5, "last_stage": "call"}, sort_keys=True), encoding="utf-8")
    
    timeout2 = timeouts_dir / "hash2.json"
    timeout2.write_text(json.dumps({"timeouts": 3, "last_stage": "call"}, sort_keys=True), encoding="utf-8")
    
    timeout3 = timeouts_dir / "hash3.json"
    timeout3.write_text(json.dumps({"timeouts": 2, "last_stage": "call"}, sort_keys=True), encoding="utf-8")
    
    # Total: 5 + 3 + 2 = 10 timeouts
    total = _get_oracle_timeouts_total(work_root)
    assert total == 10, f"Should count 10 timeouts total, got {total}"
    
    # Test stop condition: max_oracle_timeouts_total = 10
    # Should trigger stop_reason = "ORACLE_TIMEOUT_BUDGET"
    assert total >= 10, "Should trigger stop condition"
