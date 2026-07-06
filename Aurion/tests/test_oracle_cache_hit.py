"""Test oracle cache hit (TASK 3)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.oracle_openai_poll_cli import main
from aurion.tools.oracle_loop_guard import _sha256_hex


@pytest.mark.smoke
def test_oracle_cache_hit(tmp_path: Path) -> None:
    """Test that cache hit prevents API call."""
    work_root = tmp_path / "work"
    work_root.mkdir()
    
    # Create oracle structure
    oracle_root = work_root / ".aurion" / "oracle"
    outbox = oracle_root / "outbox"
    outbox.mkdir(parents=True)
    
    # Create request in new structure {meta, payload}
    # Payload must have evidence.file_refs to avoid preflight context request
    payload = {
        "request_id": "test_req_001",
        "contract_scope": ["aurion/"],
        "evidence": {
            "file_refs": ["aurion/tools/test.py"],  # Prevents preflight context request
        },
    }
    
    # Calculate request_hash as poller does (canonical JSON of payload)
    from aurion.tools.oracle_loop_guard import _canonical_json_bytes
    request_bytes = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    request_hash = _sha256_hex(request_bytes)
    
    # Create request file in new structure
    full_req_obj = {
        "meta": {
            "repo_root": str(work_root),
        },
        "payload": payload,
    }
    req_path = outbox / "req_test_req_001.json"
    req_path.write_text(json.dumps(full_req_obj, sort_keys=True, indent=2), encoding="utf-8")
    
    # Create cache file
    cache_dir = oracle_root / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{request_hash}.json"
    cache_data = {
        "request_hash": request_hash,
        "response_hash": "cached_response_hash",
        "raw_response_text": '{"output": []}',
        "parsed": {
            "request_id": "test_req_001",
            "candidates": [{
                "patch_bundle": {
                    "writes": [],
                    "deletes": [],
                },
            }],
        },
    }
    cache_path.write_text(json.dumps(cache_data, sort_keys=True, indent=2), encoding="utf-8")
    
    # Mock call_openai_oracle to verify it's NOT called (cache hit)
    with patch("aurion.tools.oracle_openai_poll_cli.call_openai_oracle") as mock_call:
        argv = [str(work_root), "--max", "1", "--model", "gpt-5", "--timeout-seconds", "180"]
        result = main(argv)
        
        # Verify call_openai_oracle was NOT called (cache hit)
        assert not mock_call.called, "call_openai_oracle should not be called when cache hit"
        
        # Verify cache hit audit event
        audit_path = oracle_root / "audit.jsonl"
        assert audit_path.exists(), "Audit log should exist"
        audit_lines = [ln.strip() for ln in audit_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        cache_hit_events = [json.loads(ln) for ln in audit_lines if json.loads(ln).get("event_type") == "ORACLE_CACHE_HIT"]
        assert len(cache_hit_events) > 0, "Should have ORACLE_CACHE_HIT audit event"
