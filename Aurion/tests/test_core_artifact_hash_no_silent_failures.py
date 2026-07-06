"""Test artifact hash no silent failures (ROI FIX 3)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
pytestmark = [pytest.mark.t0]

from aurion.runner import _artifact_written


@pytest.mark.smoke
def test_artifact_hash_write_fail_creates_audit(tmp_path: Path) -> None:
    """Test that hash write failure creates audit and returns False (ROI FIX 3)."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Create artifact
    artifact_path = workdir / "test.json"
    artifact_path.write_text('{"data": 1}', encoding="utf-8")
    
    # Create hash info directory
    hash_info_dir = workdir / ".aurion" / "artifact_hashes"
    hash_info_dir.mkdir(parents=True)
    
    import hashlib
    relpath_hash = hashlib.sha256("test.json".encode("utf-8")).hexdigest()[:16]
    hash_info_path = hash_info_dir / (relpath_hash + ".json")
    
    # Mock file write to fail (only for hash info file, not audit)
    fn = _artifact_written("test.json")
    
    # Mock open to fail only for hash info path
    original_open = open
    def mock_open(path, *args, **kwargs):
        if str(hash_info_path) in str(path):
            raise OSError("Permission denied")
        return original_open(path, *args, **kwargs)
    
    with patch("builtins.open", side_effect=mock_open):
        result = fn(str(workdir))
        assert result is False, "Should return False on write failure"
    
    # Verify audit file was created
    audit_path = workdir / ".aurion" / "logs" / "criteria_errors.jsonl"
    assert audit_path.exists(), "Audit file should be created on failure"
    
    # Verify audit contains error
    audit_lines = audit_path.read_text(encoding="utf-8").strip().split("\n")
    assert len(audit_lines) > 0, "Audit should contain error entry"
    
    audit_event = json.loads(audit_lines[-1])
    assert audit_event.get("event_type") == "ARTIFACT_HASH_WRITE_FAIL"
    assert "error" in audit_event


def test_artifact_hash_read_fail_creates_audit(tmp_path: Path) -> None:
    """Test that hash read failure creates audit and returns False (ROI FIX 3)."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    
    # Create artifact
    artifact_path = workdir / "test.json"
    artifact_path.write_text('{"data": 1}', encoding="utf-8")
    
    # Create corrupted hash file
    artifact_hashes_dir = workdir / ".aurion" / "artifact_hashes"
    artifact_hashes_dir.mkdir(parents=True)
    
    import hashlib
    relpath_hash = hashlib.sha256("test.json".encode("utf-8")).hexdigest()[:16]
    hash_file = artifact_hashes_dir / (relpath_hash + ".json")
    hash_file.write_text("invalid json", encoding="utf-8")
    
    # Check artifact (should fail on read)
    fn = _artifact_written("test.json")
    result = fn(str(workdir))
    
    # Should return False on read failure
    assert result is False, "Should return False on read failure"
    
    # Verify audit file was created
    audit_path = workdir / ".aurion" / "logs" / "criteria_errors.jsonl"
    assert audit_path.exists(), "Audit file should be created on failure"
    
    # Verify audit contains error
    audit_lines = audit_path.read_text(encoding="utf-8").strip().split("\n")
    assert len(audit_lines) > 0, "Audit should contain error entry"
    
    audit_event = json.loads(audit_lines[-1])
    assert audit_event.get("event_type") == "ARTIFACT_HASH_READ_FAIL"
