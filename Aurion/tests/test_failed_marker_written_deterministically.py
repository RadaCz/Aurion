"""Test that failed markers are written deterministically (PART 3.1)."""

import json
import tempfile
from pathlib import Path

import pytest

from aurion.tools.backlog_loop_cli import _run_one, BacklogPaths


def test_failed_marker_written_for_invalid():
    """Test that INVALID items get failed marker."""
    with tempfile.TemporaryDirectory() as tmpdir:
        queue_root = Path(tmpdir) / "queue"
        work_root = Path(tmpdir) / "work"
        
        queue_root.mkdir()
        work_root.mkdir()
        
        bp = BacklogPaths(
            backlog=queue_root / "backlog",
            done=queue_root / "done",
            failed=queue_root / "failed",
            no_progress=queue_root / "no_progress",
        )
        bp.backlog.mkdir(parents=True)
        bp.failed.mkdir(parents=True)
        
        # Create invalid work item (missing goal)
        item_path = bp.backlog / "test_invalid.json"
        work_item = {
            "id": "test-invalid-001",
            "scope": ["tests/"],
            "risk_level": "LOW",
            "success_criteria": ["test_suite_pass"],
            "tags": ["roadmap", "test"],
            # Missing goal - should be INVALID
        }
        item_path.write_text(json.dumps(work_item, sort_keys=True), encoding="utf-8")
        
        # Run item
        verdict, contract_id, workdir, action = _run_one(
            item_path=item_path,
            bp=bp,
            work_root=work_root,
            seq=1,
            attempts={},
        )
        
        assert verdict == "INVALID", "Should be INVALID"
        
        # Check failed marker exists
        failed_marker = work_root / ".aurion" / "status" / "failed" / "test-invalid-001.json"
        assert failed_marker.exists(), "Failed marker should be created for roadmap item"
        
        # Verify marker content
        marker = json.loads(failed_marker.read_text(encoding="utf-8"))
        assert marker.get("id") == "test-invalid-001"
        assert marker.get("verdict") == "INVALID"
        assert "gate_errors" in marker
        assert isinstance(marker.get("gate_errors"), list)


def test_failed_marker_written_for_policy_reject():
    """Test that POLICY_REJECT items get failed marker."""
    with tempfile.TemporaryDirectory() as tmpdir:
        queue_root = Path(tmpdir) / "queue"
        work_root = Path(tmpdir) / "work"
        
        queue_root.mkdir()
        work_root.mkdir()
        
        bp = BacklogPaths(
            backlog=queue_root / "backlog",
            done=queue_root / "done",
            failed=queue_root / "failed",
            no_progress=queue_root / "no_progress",
        )
        bp.backlog.mkdir(parents=True)
        bp.failed.mkdir(parents=True)
        
        # Create HIGH risk item without constraints (should be POLICY_REJECT)
        item_path = bp.backlog / "test_policy.json"
        work_item = {
            "id": "test-policy-001",
            "goal": "Test policy reject",
            "scope": ["tests/"],
            "risk_level": "HIGH",
            "success_criteria": ["test_suite_pass"],
            "tags": ["roadmap", "test"],
            # Missing constraints.no_nondeterminism - should be POLICY_REJECT
        }
        item_path.write_text(json.dumps(work_item, sort_keys=True), encoding="utf-8")
        
        # Run item
        verdict, contract_id, workdir, action = _run_one(
            item_path=item_path,
            bp=bp,
            work_root=work_root,
            seq=1,
            attempts={},
        )
        
        assert verdict == "POLICY_REJECT", "Should be POLICY_REJECT"
        
        # Check failed marker exists
        failed_marker = work_root / ".aurion" / "status" / "failed" / "test-policy-001.json"
        assert failed_marker.exists(), "Failed marker should be created for roadmap item"
        
        # Verify marker content
        marker = json.loads(failed_marker.read_text(encoding="utf-8"))
        assert marker.get("id") == "test-policy-001"
        assert marker.get("verdict") == "POLICY_REJECT"
        assert "policy_errors" in marker
        assert isinstance(marker.get("policy_errors"), list)
