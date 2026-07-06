"""Test Studio README generator and health.json."""

import json
import tempfile
import zipfile
from pathlib import Path

import pytest
pytestmark = [pytest.mark.studio]

from studio.tools.readme_generator import generate_readme
from studio.health import generate_studio_health, write_studio_health

def test_studio_readme_generator():
    """Test README.md generator."""
    readme = generate_readme(
        order_id="test_order_001",
        stage="DEMO_READY",
        run_id="run_001",
        order_data={"template_id": "test_template"},
        demo_data={"output": "test"},
    )
    
    assert "# Studio Deliverable" in readme
    assert "test_order_001" in readme
    assert "DEMO_READY" in readme
    assert "test_template" in readme
    assert "README.md" not in readme  # Should not include itself

def test_studio_health_generation():
    """Test studio health.json generation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir) / "workdir"
        repo_root = Path(tmpdir) / "repo"
        workdir.mkdir()
        repo_root.mkdir()
        
        # Create minimal structure
        (workdir / "orders").mkdir()
        (workdir / "outputs").mkdir()
        (repo_root / "studio" / "out").mkdir(parents=True)
        
        # Create test order
        (workdir / "orders" / "order_001.json").write_text(
            '{"order_id": "order_001", "status": "NEW"}',
            encoding="utf-8"
        )
        
        # Create test output
        (workdir / "outputs" / "order_001").mkdir()
        (workdir / "outputs" / "order_001" / "demo.json").write_text(
            '{"demo": "test"}',
            encoding="utf-8"
        )
        
        # Generate health
        health = generate_studio_health(str(workdir), repo_root)
        
        assert health.get("schema") == "studio_health_v1"
        assert health.get("status") == "ok"
        assert health.get("orders_count") == 1
        assert health.get("demo_outputs_count") == 1
        assert health.get("full_outputs_count") == 0

def test_studio_health_write():
    """Test writing studio health.json."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir) / "workdir"
        repo_root = Path(tmpdir) / "repo"
        workdir.mkdir()
        repo_root.mkdir()
        
        # Create minimal structure
        (workdir / "orders").mkdir()
        (repo_root / "studio" / "out").mkdir(parents=True)
        
        # Write health
        health_path = write_studio_health(str(workdir), repo_root)
        
        assert health_path.exists(), "health.json should be created"
        assert health_path.name == "health.json"
        
        # Verify content
        with open(health_path, "r", encoding="utf-8") as f:
            health_data = json.load(f)
        
        assert health_data.get("schema") == "studio_health_v1"
        assert health_data.get("status") == "ok"
