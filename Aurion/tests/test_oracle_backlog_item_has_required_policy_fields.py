"""Test that oracle backlog items have required policy fields."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.oracle_queue import ingest_oracle_inbox


@pytest.mark.smoke
def test_oracle_backlog_item_has_required_policy_fields(tmp_path: Path) -> None:
    """Test that oracle backlog items have scope, forbidden, required_tests, success_criteria, tags."""
    work_root = tmp_path / "work"
    queue_root = tmp_path / "queue"
    work_root.mkdir()
    queue_root.mkdir()
    
    # Create oracle structure
    oracle_root = work_root / ".aurion" / "oracle"
    inbox = oracle_root / "inbox"
    inbox.mkdir(parents=True)
    
    # Create backlog directory
    backlog_dir = queue_root / "backlog"
    backlog_dir.mkdir(parents=True)
    
    # Create oracle response with patch_bundle
    request_id = "test_req_001"
    resp_obj = {
        "request_id": request_id,
        "candidates": [{
            "patch_bundle": {
                "writes": [{
                    "path": "aurion/tools/test.py",
                    "content": "# test",
                    "encoding": "utf-8",
                }],
                "deletes": [],
            },
            "confidence": 0.8,
            "rationale": "Test fix",
            "score": 100,
        }],
    }
    
    # Create request file in outbox (needed for ingest to find contract_scope)
    # Add test_results to provide evidence for gate
    outbox = oracle_root / "outbox"
    outbox.mkdir(parents=True)
    req_obj = {
        "meta": {
            "repo_root": str(work_root),
        },
        "payload": {
            "request_id": request_id,
            "contract_scope": ["aurion/"],
            "contract_forbidden": ["aurion/tests/"],
            "test_results": [{
                "file_refs": ["aurion/tools/test.py"],
            }],
        },
    }
    req_path = outbox / f"req_{request_id}.json"
    req_path.write_text(json.dumps(req_obj, sort_keys=True, indent=2), encoding="utf-8")
    
    # Create response file
    resp_path = inbox / f"resp_{request_id}.json"
    resp_path.write_text(json.dumps(resp_obj, sort_keys=True, indent=2), encoding="utf-8")
    
    # Mock gate to always accept (so we can test field setting)
    from unittest.mock import patch
    from types import SimpleNamespace
    
    # Mock the import inside ingest_oracle_inbox
    mock_decision = SimpleNamespace(decision="ACCEPT", reasons=[])
    mock_gate_res = SimpleNamespace(
        decisions=[mock_decision],
        context_request=None,
        gate_hash="test_hash",
    )
    
    with patch("aurion.evidence.reasoner_v2.gate_candidates_v2", return_value=mock_gate_res):
        # Ingest oracle response
        result = ingest_oracle_inbox(
            queue_root=queue_root,
            work_root=work_root,
            default_scope=("aurion/",),  # Match contract_scope
            risk_level="LOW",
            required_tests=("core_smoke",),
        )
    
    # Verify backlog item was created
    assert result.created > 0, f"Should create at least one backlog item, got created={result.created}, skipped={result.skipped}"
    
    # Find created backlog item
    backlog_files = list(backlog_dir.glob("oracle_*.json"))
    assert len(backlog_files) > 0, "Should have oracle backlog items"
    
    # Read first backlog item
    backlog_item = json.loads(backlog_files[0].read_text(encoding="utf-8"))
    
    # Verify required fields
    assert "scope" in backlog_item, "Should have scope field"
    assert backlog_item["scope"] == ["aurion/"], "Scope should match contract_scope from request"
    
    assert "forbidden" in backlog_item, "Should have forbidden field"
    assert backlog_item["forbidden"] == ["aurion/tests/"], "Forbidden should match contract_forbidden from request"
    
    assert "required_tests" in backlog_item, "Should have required_tests field"
    assert backlog_item["required_tests"] == ["core_smoke"], "Required tests should match parameter"
    
    assert "success_criteria" in backlog_item, "Should have success_criteria field"
    assert isinstance(backlog_item["success_criteria"], list), "success_criteria should be a list"
    assert "test_suite_pass" in backlog_item["success_criteria"], "Should include test_suite_pass"
    
    assert "tags" in backlog_item, "Should have tags field"
    assert "oracle" in backlog_item["tags"], "Should have 'oracle' tag"
