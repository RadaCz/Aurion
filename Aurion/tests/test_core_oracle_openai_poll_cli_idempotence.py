"""Tests for BLOCKER 4: Windows outbox rename idempotence."""

from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.oracle_openai_poll_cli import _safe_rename_to_sent


def test_poller_sent_rename_idempotent_when_sent_exists(tmp_path: Path) -> None:
    """Test that _safe_rename_to_sent handles FileExistsError idempotently."""
    work_root = tmp_path / "work"
    oracle_root = work_root / ".aurion" / "oracle"
    oracle_root.mkdir(parents=True, exist_ok=True)
    
    request_id = "oracle_000001_c1_deadbeef"
    req_obj = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
    }
    
    # Create request file
    req_path = tmp_path / f"req_{request_id}.json"
    req_path.write_text(json.dumps(req_obj, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    
    # Pre-create .sent file (simulating collision on Windows)
    sent_path = req_path.with_suffix(req_path.suffix + ".sent")
    sent_path.write_text("{}", encoding="utf-8")
    
    # Call safe rename (should handle FileExistsError)
    _safe_rename_to_sent(req_path=req_path, req_obj=req_obj, work_root=work_root)
    
    # Should create duplicate with hash suffix
    dup_files = list(tmp_path.glob(f"req_{request_id}.json.sent_dup_*"))
    assert len(dup_files) == 1
    
    # Should create audit event
    audit_path = oracle_root / "audit.jsonl"
    assert audit_path.exists()
    with audit_path.open("r", encoding="utf-8") as f:
        lines = f.readlines()
        collision_events = [l for l in lines if '"event_type":"ORACLE_OUTBOX_COLLISION"' in l]
        assert len(collision_events) == 1
        event = json.loads(collision_events[0])
        assert event["event_type"] == "ORACLE_OUTBOX_COLLISION"
        assert event["request_id"] == request_id
        assert "hash8" in event
