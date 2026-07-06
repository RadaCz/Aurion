"""Test that roadmap_seeder normalizes risk_level and constraints (PART 2.2)."""

import json
import tempfile
from pathlib import Path

import pytest

from aurion.tools.roadmap_seeder import seed_roadmap_items
from aurion.tools.factory_autopilot_cli import _canonical_json_bytes, _sha256_hex


def test_roadmap_seeder_normalizes_med_to_medium():
    """Test that seeder normalizes MED → MEDIUM."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        
        repo_root.mkdir()
        work_root.mkdir()
        queue_root.mkdir()
        
        # Create roadmap with MED risk_level
        roadmap_path = repo_root / "roadmaps" / "roadmap_v3.json"
        roadmap_path.parent.mkdir(parents=True, exist_ok=True)
        roadmap = {
            "version": 3,
            "items": [{
                "id": "test-med-001",
                "bucket": "ops",
                "goal": "Test MED normalization",
                "scope": ["tests/"],
                "risk_level": "MED",  # Should be normalized to MEDIUM
                "success_criteria": ["test_suite_pass"],
                "tags": ["roadmap", "test"],
            }],
        }
        roadmap_path.write_text(json.dumps(roadmap, sort_keys=True), encoding="utf-8")
        
        # Seed
        result = seed_roadmap_items(
            repo_root=repo_root,
            work_root=work_root,
            queue_root=queue_root,
            roadmap_path=roadmap_path,
            max_items=5,
        )
        
        assert result.get("created") == 1, "Should create 1 item"
        
        # Check backlog file
        backlog_dir = queue_root / "backlog"
        backlog_files = list(backlog_dir.glob("roadmap_test-med-001_*.json"))
        assert len(backlog_files) == 1, "Should have exactly one backlog file"
        
        # Read and verify normalization
        backlog_item = json.loads(backlog_files[0].read_text(encoding="utf-8"))
        assert backlog_item.get("risk_level") == "MEDIUM", "MED should be normalized to MEDIUM"
        
        # Verify deterministic filename (hash from normalized item)
        expected_hash = _sha256_hex(_canonical_json_bytes(backlog_item))[:8]
        assert backlog_files[0].name == f"roadmap_test-med-001_{expected_hash}.json", "Filename should use hash of normalized item"


def test_roadmap_seeder_adds_constraints_for_high_risk():
    """Test that seeder adds constraints.no_nondeterminism=True for HIGH risk."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        
        repo_root.mkdir()
        work_root.mkdir()
        queue_root.mkdir()
        
        # Create roadmap with HIGH risk_level without constraints
        roadmap_path = repo_root / "roadmaps" / "roadmap_v3.json"
        roadmap_path.parent.mkdir(parents=True, exist_ok=True)
        roadmap = {
            "version": 3,
            "items": [{
                "id": "test-high-001",
                "bucket": "ops",
                "goal": "Test HIGH constraints normalization",
                "scope": ["tests/"],
                "risk_level": "HIGH",
                "success_criteria": ["test_suite_pass"],
                "tags": ["roadmap", "test"],
                # No constraints - should be added
            }],
        }
        roadmap_path.write_text(json.dumps(roadmap, sort_keys=True), encoding="utf-8")
        
        # Seed
        result = seed_roadmap_items(
            repo_root=repo_root,
            work_root=work_root,
            queue_root=queue_root,
            roadmap_path=roadmap_path,
            max_items=5,
        )
        
        assert result.get("created") == 1, "Should create 1 item"
        
        # Check backlog file
        backlog_dir = queue_root / "backlog"
        backlog_files = list(backlog_dir.glob("roadmap_test-high-001_*.json"))
        assert len(backlog_files) == 1, "Should have exactly one backlog file"
        
        # Read and verify constraints added
        backlog_item = json.loads(backlog_files[0].read_text(encoding="utf-8"))
        constraints = backlog_item.get("constraints", {})
        assert isinstance(constraints, dict), "Should have constraints dict"
        assert constraints.get("no_nondeterminism") is True, "HIGH risk should have no_nondeterminism=True"


def test_roadmap_seeder_preserves_existing_constraints():
    """Test that seeder preserves existing constraints when adding no_nondeterminism."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        work_root = Path(tmpdir) / "work"
        queue_root = Path(tmpdir) / "queue"
        
        repo_root.mkdir()
        work_root.mkdir()
        queue_root.mkdir()
        
        # Create roadmap with HIGH risk_level with existing constraints
        roadmap_path = repo_root / "roadmaps" / "roadmap_v3.json"
        roadmap_path.parent.mkdir(parents=True, exist_ok=True)
        roadmap = {
            "version": 3,
            "items": [{
                "id": "test-high-002",
                "bucket": "ops",
                "goal": "Test HIGH constraints preservation",
                "scope": ["tests/"],
                "risk_level": "HIGH",
                "success_criteria": ["test_suite_pass"],
                "tags": ["roadmap", "test"],
                "constraints": {
                    "custom_field": "value",
                    # no_nondeterminism missing - should be added
                },
            }],
        }
        roadmap_path.write_text(json.dumps(roadmap, sort_keys=True), encoding="utf-8")
        
        # Seed
        result = seed_roadmap_items(
            repo_root=repo_root,
            work_root=work_root,
            queue_root=queue_root,
            roadmap_path=roadmap_path,
            max_items=5,
        )
        
        assert result.get("created") == 1, "Should create 1 item"
        
        # Check backlog file
        backlog_dir = queue_root / "backlog"
        backlog_files = list(backlog_dir.glob("roadmap_test-high-002_*.json"))
        assert len(backlog_files) == 1, "Should have exactly one backlog file"
        
        # Read and verify constraints preserved and added
        backlog_item = json.loads(backlog_files[0].read_text(encoding="utf-8"))
        constraints = backlog_item.get("constraints", {})
        assert constraints.get("custom_field") == "value", "Should preserve existing constraints"
        assert constraints.get("no_nondeterminism") is True, "Should add no_nondeterminism=True"
