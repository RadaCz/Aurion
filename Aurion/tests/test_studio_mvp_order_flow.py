"""Test Studio MVP order flow (C1) - no oracle, stub."""

import json
import tempfile
from pathlib import Path
from unittest import mock

import pytest
pytestmark = [pytest.mark.studio]

from studio.mvp_order_flow_v1 import (
    create_order_mvp,
    create_deliverable_manifest_mvp,
    process_order_flow_mvp,
    process_order_to_demo_mvp,
    process_order_to_full_mvp,
)

def test_studio_mvp_order_flow_create_order():
    """Test creating order and writing to studio/out/orders/<id>.json."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        
        # Create minimal Studio structure
        (workdir / "orders").mkdir()
        (workdir / "outputs").mkdir()
        (workdir / "payments").mkdir()
        (workdir / "runs").mkdir()
        (workdir / "exports").mkdir()
        
        # Mock template_ids to return a test template
        with mock.patch("studio.mvp_order_flow_v1.template_ids", return_value=["test_template"]):
            with mock.patch("studio.mvp_order_flow_v1.normalize_options", return_value={}):
                with mock.patch("studio.mvp_order_flow_v1.create_order_from_template") as mock_create:
                    # Mock create_order_from_template to create a dummy order
                    order_path = workdir / "orders" / "test_order.json"
                    order_path.write_text(json.dumps({"order_id": "test_order", "status": "NEW"}), encoding="utf-8")
                    mock_create.return_value = str(order_path)
                    
                    result = create_order_mvp(
                        repo_root=repo_root,
                        workdir=workdir,
                        template_id="test_template",
                        options={},
                    )
                    
                    # Verify order was created
                    assert "order_id" in result
                    assert "order_path" in result
                    assert "order_hash" in result
                    
                    # Verify order file exists in studio/out/orders/
                    out_order_path = repo_root / "studio" / "out" / "orders" / f"{result['order_id']}.json"
                    assert out_order_path.exists(), "Order should be written to studio/out/orders/"
                    
                    # Verify hash matches
                    import hashlib
                    with open(out_order_path, "rb") as f:
                        expected_hash = hashlib.sha256(f.read()).hexdigest()
                    assert result["order_hash"] == expected_hash

def test_studio_mvp_order_flow_manifest():
    """Test creating deliverable manifest with SHA256 hashes."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        
        # Create order file
        order_id = "test_order"
        order_path = repo_root / "studio" / "out" / "orders" / f"{order_id}.json"
        order_path.parent.mkdir(parents=True, exist_ok=True)
        order_path.write_text(json.dumps({"order_id": order_id}), encoding="utf-8")
        
        # Create demo ZIP
        demo_zip = repo_root / "studio" / "out" / "demo" / f"{order_id}.zip"
        demo_zip.parent.mkdir(parents=True, exist_ok=True)
        demo_zip.write_bytes(b"demo zip content")
        
        result = create_deliverable_manifest_mvp(
            repo_root=repo_root,
            workdir=workdir,
            order_id=order_id,
        )
        
        # Verify manifest was created
        assert "manifest_path" in result
        assert "manifest_hash" in result
        assert "artifacts" in result
        
        # Verify manifest file exists
        manifest_path = Path(result["manifest_path"])
        assert manifest_path.exists(), "Manifest should be written to studio/out/manifest/"
        
        # Verify manifest contains artifacts with hashes
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        
        assert manifest["schema"] == "studio_deliverable_manifest_v1"
        assert manifest["order_id"] == order_id
        assert len(manifest["artifacts"]) >= 1
        
        # Verify each artifact has sha256
        for artifact in manifest["artifacts"]:
            assert "type" in artifact
            assert "path" in artifact
            assert "sha256" in artifact
            assert len(artifact["sha256"]) == 64  # SHA256 hex length
