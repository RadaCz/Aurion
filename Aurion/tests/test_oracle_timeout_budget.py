"""Test oracle timeout budget (TASK 4)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.oracle_openai_poll_cli import main
from aurion.tools.oracle_openai_client import OracleCallResult, OracleCallError


@pytest.mark.smoke
def test_oracle_timeout_budget_exhausted(tmp_path: Path) -> None:
    """Test that 3 timeouts mark request as exhausted."""
    work_root = tmp_path / "work"
    work_root.mkdir()
    
    # Create oracle structure
    oracle_root = work_root / ".aurion" / "oracle"
    outbox = oracle_root / "outbox"
    outbox.mkdir(parents=True)
    
    # Create request in new structure {meta, payload}
    payload = {
        "request_id": "test_req_001",
        "contract_scope": ["aurion/"],
        "evidence": {
            "file_refs": ["aurion/tools/test.py"],  # Prevents preflight context request
        },
    }
    
    # Calculate request_hash as poller does (canonical JSON of payload)
    from aurion.tools.oracle_loop_guard import _sha256_hex, _canonical_json_bytes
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
    
    # Create timeout marker with 3 timeouts (exhausted)
    timeouts_dir = oracle_root / "timeouts"
    timeouts_dir.mkdir(parents=True)
    timeout_marker = timeouts_dir / f"{request_hash}.json"
    timeout_marker.write_text(
        json.dumps({"timeouts": 3, "last_stage": "call"}, sort_keys=True),
        encoding="utf-8"
    )
    
    # Run poller (should not call API, should mark as exhausted)
    with patch("aurion.tools.oracle_openai_client.call_openai_oracle") as mock_call:
        argv = [str(work_root), "--max", "1", "--model", "gpt-5", "--timeout-seconds", "180", "--max-timeouts-per-request", "3"]
        result = main(argv)
        
        # Verify API was NOT called (exhausted)
        assert not mock_call.called, "API should not be called when timeout budget exhausted"
        
        # Verify exhausted marker exists
        exhausted_path = req_path.with_suffix(req_path.suffix + ".oracle_timeout_exhausted")
        assert exhausted_path.exists(), "Request should be marked as exhausted"
        
        # Verify audit event
        audit_path = oracle_root / "audit.jsonl"
        if audit_path.exists():
            audit_lines = [ln.strip() for ln in audit_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            exhausted_events = [json.loads(ln) for ln in audit_lines if json.loads(ln).get("event_type") == "ORACLE_TIMEOUT_EXHAUSTED"]
            assert len(exhausted_events) > 0, "Should have ORACLE_TIMEOUT_EXHAUSTED audit event"


def test_oracle_timeout_creates_marker(tmp_path: Path) -> None:
    """Test that timeout creates marker and skips retry in same run."""
    work_root = tmp_path / "work"
    work_root.mkdir()
    
    # Create oracle structure
    oracle_root = work_root / ".aurion" / "oracle"
    outbox = oracle_root / "outbox"
    outbox.mkdir(parents=True)
    
    # Create request in new structure {meta, payload}
    payload = {
        "request_id": "test_req_001",
        "contract_scope": ["aurion/"],
        "evidence": {
            "file_refs": ["aurion/tools/test.py"],  # Prevents preflight context request
        },
    }
    
    # Calculate request_hash as poller does (canonical JSON of payload)
    from aurion.tools.oracle_loop_guard import _sha256_hex, _canonical_json_bytes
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
    
    # Mock timeout error - use actual request_hash
    import socket
    timeout_error = OracleCallError(
        error_type="socket.timeout",
        error_message="Request timed out",
        request_hash=request_hash,
        stage="call",
    )
    timeout_result = OracleCallResult(
        request_hash=request_hash,
        response_hash="",
        raw_response_text="",
        parsed={},
        error=timeout_error,
    )
    
    with patch("aurion.tools.oracle_openai_poll_cli.call_openai_oracle", return_value=timeout_result):
        argv = [str(work_root), "--max", "1", "--model", "gpt-5", "--timeout-seconds", "180", "--max-timeouts-per-request", "3"]
        result = main(argv)
        
        # Verify timeout marker created
        timeout_marker = oracle_root / "timeouts" / f"{request_hash}.json"
        assert timeout_marker.exists(), "Timeout marker should be created"
        
        timeout_data = json.loads(timeout_marker.read_text(encoding="utf-8"))
        assert timeout_data["timeouts"] == 1, "Should have 1 timeout"
        assert timeout_data["last_stage"] == "call"
        
        # Verify request was skipped (not retried in same run)
        # Request is renamed to .skipped_timeout
        skipped_path = req_path.with_name(req_path.stem + ".skipped_timeout")
        assert skipped_path.exists(), f"Request should be skipped (cycle-based backoff), expected {skipped_path}"
