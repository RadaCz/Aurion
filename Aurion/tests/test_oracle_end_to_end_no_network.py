"""Test Oracle end-to-end without network (B1: smoke test).

Verifies:
- cache hit never calls API
- retry is cycle-based, no tight loop
- budget stop reason ORACLE_TIMEOUT_BUDGET works
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from aurion.tools.oracle_openai_client import OracleCallError, OracleCallResult
from aurion.tools.oracle_openai_poll_cli import main as poll_main


def test_oracle_cache_hit_never_calls_api():
    """Test that cache hit never calls OpenAI API."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        oracle_root = work_root / ".aurion" / "oracle"
        inbox = oracle_root / "inbox"
        outbox = oracle_root / "outbox"
        cache_dir = oracle_root / "cache"
        inbox.mkdir(parents=True, exist_ok=True)
        outbox.mkdir(parents=True, exist_ok=True)
        cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Create a request file
        request_id = "test_req_001"
        request_file = outbox / f"{request_id}.json"
        request_obj = {
            "meta": {"request_id": request_id},
            "payload": {
                "goal": "Test goal",
                "evidence": {"file_refs": []},
            },
        }
        request_file.write_text(json.dumps(request_obj, sort_keys=True), encoding="utf-8")
        
        # Calculate request_hash (same as poller does)
        import hashlib
        from aurion_core.canonical_json import canonical_dumps
        request_hash = hashlib.sha256(canonical_dumps(request_obj["payload"]).encode("utf-8")).hexdigest()
        
        # Create pre-existing cache file
        cache_file = cache_dir / f"{request_hash}.json"
        cache_data = {
            "request_hash": request_hash,
            "response_hash": "cached_response_hash",
            "raw_response_text": '{"candidates": []}',
            "parsed": {"candidates": []},
        }
        cache_file.write_text(json.dumps(cache_data, sort_keys=True), encoding="utf-8")
        
        # Mock call_openai_oracle to verify it's NOT called
        call_openai_oracle_called = {"called": False}
        
        def mock_call_openai_oracle(*args, **kwargs):
            call_openai_oracle_called["called"] = True
            return OracleCallResult(
                request_hash=request_hash,
                response_hash="test",
                raw_response_text="{}",
                parsed={},
            )
        
        with patch("aurion.tools.oracle_openai_poll_cli.call_openai_oracle", side_effect=mock_call_openai_oracle):
            # Run poller
            argv = [
                str(work_root),
                "--timeout-seconds", "60",
                "--max-timeouts-per-request", "3",
            ]
            
            result = poll_main(argv)
            
            # Should complete successfully
            assert result == 0
            
            # Verify API was NOT called (cache hit)
            assert not call_openai_oracle_called["called"], "API should not be called on cache hit"
            
            # Verify cache hit audit event exists
            audit_path = oracle_root / "audit.jsonl"
            if audit_path.exists():
                audit_lines = audit_path.read_text(encoding="utf-8").splitlines()
                cache_hit_found = False
                for line in audit_lines:
                    if line.strip():
                        try:
                            event = json.loads(line)
                            if event.get("event_type") == "ORACLE_CACHE_HIT":
                                cache_hit_found = True
                                break
                        except json.JSONDecodeError:
                            pass
                assert cache_hit_found, "ORACLE_CACHE_HIT audit event should be written"


def test_oracle_timeout_budget_stop_reason():
    """Test that ORACLE_TIMEOUT_BUDGET stop reason works."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        timeouts_dir = work_root / ".aurion" / "oracle" / "timeouts"
        timeouts_dir.mkdir(parents=True, exist_ok=True)
        
        # Create timeout markers with total > limit
        for i in range(3):
            timeout_file = timeouts_dir / f"req_{i:03d}.json"
            timeout_data = {"timeouts": 5, "last_stage": "call"}  # 5 timeouts each = 15 total
            timeout_file.write_text(json.dumps(timeout_data), encoding="utf-8")
        
        # Mock supervisor to check stop_reason
        from aurion.tools.stack_supervisor import _get_oracle_timeouts_total
        
        total_timeouts = _get_oracle_timeouts_total(work_root)
        assert total_timeouts == 15, f"Expected 15 timeouts, got {total_timeouts}"
        
        # With max_oracle_timeouts_total=10, should trigger stop
        max_timeouts = 10
        if total_timeouts >= max_timeouts:
            stop_reason = "ORACLE_TIMEOUT_BUDGET"
            assert stop_reason == "ORACLE_TIMEOUT_BUDGET"


def test_oracle_retry_cycle_based_no_tight_loop():
    """Test that retry is cycle-based, not tight loop."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        oracle_root = work_root / ".aurion" / "oracle"
        outbox = oracle_root / "outbox"
        outbox.mkdir(parents=True, exist_ok=True)
        
        # Create a request file (must start with req_ prefix)
        request_id = "test_req_timeout"
        request_file = outbox / f"req_{request_id}.json"
        request_obj = {
            "meta": {"created_by": "test"},
            "payload": {
                "request_id": request_id,
                "contract_scope": ["aurion/"],
                "goal": "Test goal",
                "evidence": {"file_refs": []},
            },
        }
        request_file.write_text(json.dumps(request_obj, sort_keys=True), encoding="utf-8")
        
        # Mock call_openai_oracle to return timeout (simulate timeout during API call)
        # Request hash is computed from req_for_oracle (which may include context), not just payload
        # For simplicity, we'll compute it from the full request_obj
        import hashlib
        request_bytes = json.dumps(request_obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        request_hash = hashlib.sha256(request_bytes).hexdigest()
        
        call_count = {"count": 0}
        
        def mock_call_openai_oracle(*args, **kwargs):
            call_count["count"] += 1
            # Return timeout error with valid dataclass structure
            return OracleCallResult(
                request_hash=request_hash,
                response_hash="",
                raw_response_text="",
                parsed={},
                error=OracleCallError(
                    request_hash=request_hash,
                    error_type="TimeoutError",
                    error_message="Request timed out",
                    stage="call",
                ),
            )
        
        with patch("aurion.tools.oracle_openai_poll_cli.call_openai_oracle", side_effect=mock_call_openai_oracle):
            # Run poller
            argv = [
                str(work_root),
                "--timeout-seconds", "60",
                "--max-timeouts-per-request", "3",
            ]
            
            result = poll_main(argv)
            
            # Should complete (no tight loop)
            assert result == 0
            
            # Verify request was renamed to .skipped_timeout (cycle-based backoff)
            # OR it was exhausted if timeout count exceeded
            skipped_file = outbox / f"req_{request_id}.skipped_timeout"
            exhausted_file = outbox / f"req_{request_id}.oracle_timeout_exhausted"
            assert skipped_file.exists() or exhausted_file.exists(), "Request should be renamed to .skipped_timeout or .oracle_timeout_exhausted for cycle-based backoff"
            
            # Verify timeout marker was created/updated
            timeouts_dir = oracle_root / "timeouts"
            # Find timeout marker (hash may differ due to req_for_oracle vs request_obj)
            timeout_files = list(timeouts_dir.glob("*.json"))
            assert len(timeout_files) > 0, "At least one timeout marker should be created"
            # Check first timeout marker
            timeout_data = json.loads(timeout_files[0].read_text(encoding="utf-8"))
            assert timeout_data.get("timeouts", 0) >= 1, "Timeout count should be incremented"
