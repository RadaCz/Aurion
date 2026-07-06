"""Test Studio ZIP determinism (C1)."""

import hashlib
import tempfile
import zipfile
from pathlib import Path

import pytest
pytestmark = [pytest.mark.studio, pytest.mark.determinism]

from studio.api import export_run_bundle

def test_studio_zip_determinism():
    """Test that ZIP files are deterministic (same content = same hash)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir) / "workdir"
        workdir.mkdir()
        
        # Create minimal Studio structure
        (workdir / "orders").mkdir()
        (workdir / "outputs").mkdir()
        (workdir / "runs").mkdir()
        (workdir / "exports").mkdir()
        
        order_id = "test_order"
        stage = "DEMO_READY"
        run_id = "run_001"
        
        # Create order file
        order_path = workdir / "orders" / f"{order_id}.json"
        order_path.write_text('{"order_id": "test_order", "status": "NEW"}', encoding="utf-8")
        
        # Create run directory structure
        run_dir = workdir / "runs" / "orders" / order_id / stage / run_id
        run_dir.mkdir(parents=True)
        
        # Create meta.json and proof.json
        (run_dir / "meta.json").write_text('{"run_id": "run_001"}', encoding="utf-8")
        (run_dir / "proof.json").write_text('{"proof": "test"}', encoding="utf-8")
        
        # Create demo output
        demo_dir = workdir / "outputs" / order_id
        demo_dir.mkdir(parents=True)
        (demo_dir / "demo.json").write_text('{"kind": "demo"}', encoding="utf-8")
        
        # Export ZIP twice
        zip1_path = workdir / "exports" / "test1.zip"
        zip2_path = workdir / "exports" / "test2.zip"
        
        hash1 = export_run_bundle(str(workdir), order_id, stage, run_id, str(zip1_path))
        hash2 = export_run_bundle(str(workdir), order_id, stage, run_id, str(zip2_path))
        
        # Verify hashes are identical
        assert hash1 == hash2, "ZIP files should have identical hashes (deterministic)"
        
        # Verify ZIP file contents are identical
        with open(zip1_path, "rb") as f:
            zip1_bytes = f.read()
        with open(zip2_path, "rb") as f:
            zip2_bytes = f.read()
        
        assert zip1_bytes == zip2_bytes, "ZIP file bytes should be identical"
        
        # Verify ZIP entries are in deterministic order
        with zipfile.ZipFile(zip1_path, "r") as zf:
            entries1 = sorted(zf.namelist())
        
        with zipfile.ZipFile(zip2_path, "r") as zf:
            entries2 = sorted(zf.namelist())
        
        assert entries1 == entries2, "ZIP entries should be in same order"
        
        # Verify all entries have fixed timestamps (1980-01-01)
        with zipfile.ZipFile(zip1_path, "r") as zf:
            for info in zf.infolist():
                # Check timestamp is fixed (1980-01-01)
                assert info.date_time[0] == 1980, "ZIP entry should have fixed year 1980"
                assert info.date_time[1] == 1, "ZIP entry should have fixed month 1"
                assert info.date_time[2] == 1, "ZIP entry should have fixed day 1"
