"""Test studio cleanup audit JSONL (MVP 1.0 REAL LOCKDOWN)."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
pytestmark = [pytest.mark.studio]

from studio.api import export_run_bundle, _append_studio_cleanup_audit

def test_studio_cleanup_audit_jsonl_on_rmtree_fail():
    """Test that cleanup failures are audited to JSONL."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir)
        orders_dir = work_root / "orders"
        runs_dir = work_root / "runs" / "orders" / "test_order" / "DEMO" / "run_001"
        outputs_dir = work_root / "outputs" / "test_order" / "project"
        (outputs_dir / "__pycache__").mkdir(parents=True, exist_ok=True)
        
        # Create minimal order
        orders_dir.mkdir(parents=True)
        (orders_dir / "test_order.json").write_text('{"order_id": "test_order", "status": "NEW"}', encoding="utf-8")
        
        # Create minimal run
        runs_dir.mkdir(parents=True)
        (runs_dir / "meta.json").write_text('{"run_id": "run_001"}', encoding="utf-8")
        (runs_dir / "proof.json").write_text('{"proof": "test"}', encoding="utf-8")
        
        # Create output with __pycache__
        (outputs_dir / "__pycache__" / "test.pyc").write_bytes(b"test")
        
        # Mock shutil.rmtree to raise OSError
        with patch("shutil.rmtree", side_effect=OSError("Permission denied")):
            # Try to export bundle (will trigger cleanup)
            out_zip = work_root / "test.zip"
            try:
                export_run_bundle(
                    workdir=str(work_root),
                    order_id="test_order",
                    stage="DEMO",
                    run_id="run_001",
                    out_zip=str(out_zip),
                )
            except (OSError, FileNotFoundError):
                # Export may fail, but audit should be written
                pass
        
        # Verify audit file was created
        audit_path = work_root / ".aurion" / "logs" / "studio_bundle_cleanup_errors.jsonl"
        assert audit_path.exists(), "Audit file should be created"
        
        # Verify audit content
        with open(audit_path, "r", encoding="utf-8") as f:
            lines = [ln.strip() for ln in f.readlines() if ln.strip()]
        
        assert len(lines) > 0, "Audit file should contain at least one entry"
        
        # Parse first entry
        entry = json.loads(lines[0])
        assert "code" in entry, "Audit entry should have 'code'"
        assert "path" in entry, "Audit entry should have 'path'"
        assert "error" in entry, "Audit entry should have 'error'"
        assert entry["code"] == "STUDIO_CLEANUP_REMOVE_FAIL", "Code should be STUDIO_CLEANUP_REMOVE_FAIL"

def test_studio_cleanup_audit_helper():
    """Test _append_studio_cleanup_audit helper function."""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir)
        
        # Call audit helper
        _append_studio_cleanup_audit(
            work_root=str(work_root),
            code="TEST_CODE",
            error="Test error",
            path="/test/path",
        )
        
        # Verify audit file was created
        audit_path = work_root / ".aurion" / "logs" / "studio_bundle_cleanup_errors.jsonl"
        assert audit_path.exists(), "Audit file should be created"
        
        # Verify content
        with open(audit_path, "r", encoding="utf-8") as f:
            content = f.read().strip()
        
        assert content, "Audit file should not be empty"
        entry = json.loads(content)
        assert entry["code"] == "TEST_CODE"
        assert entry["error"] == "Test error"
        assert entry["path"] == "/test/path"
