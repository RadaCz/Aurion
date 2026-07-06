"""Test artifact hash naming (ROI FIX 2: no collisions)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.runner import _artifact_written


@pytest.mark.smoke
def test_artifact_hash_naming_no_collision(tmp_path: Path) -> None:
    """Test that hash-based naming prevents collisions (ROI FIX 2)."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Create two artifacts with paths that would collide with replace("/", "_")
    artifact1_path = workdir / "a" / "b" / "c.json"
    artifact1_path.parent.mkdir(parents=True)
    artifact1_path.write_text('{"data": 1}', encoding="utf-8")
    
    artifact2_path = workdir / "a_b" / "c.json"
    artifact2_path.parent.mkdir(parents=True)
    artifact2_path.write_text('{"data": 2}', encoding="utf-8")
    
    # These would collide with replace("/", "_") → "a_b_c.json"
    relpath1 = "a/b/c.json"
    relpath2 = "a_b/c.json"
    
    # Check both artifacts
    fn1 = _artifact_written(relpath1)
    fn2 = _artifact_written(relpath2)
    
    assert fn1(str(workdir)) is True
    assert fn2(str(workdir)) is True
    
    # Verify hash files are different (no collision)
    artifact_hashes_dir = workdir / ".aurion" / "artifact_hashes"
    hash_files = sorted(artifact_hashes_dir.iterdir())
    
    assert len(hash_files) == 2, "Should have 2 separate hash files"
    
    # Verify hash files contain correct artifact paths
    for hash_file in hash_files:
        hash_info = json.loads(hash_file.read_text(encoding="utf-8"))
        artifact = hash_info.get("artifact")
        assert artifact in (relpath1, relpath2), f"Hash file should contain correct artifact path: {artifact}"
        
        # Verify hash filename matches SHA256 of artifact path
        expected_hash = hashlib.sha256(artifact.encode("utf-8")).hexdigest()[:16]
        assert hash_file.stem == expected_hash, "Hash filename should match SHA256 of artifact path"
