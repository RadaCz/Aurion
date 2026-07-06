"""Test archive collision hash handling."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.stack_supervisor import _archive_oracle_files, _sha256_hex


@pytest.mark.smoke
def test_oracle_archive_collision_hash(tmp_path: Path) -> None:
    """Test that archive handles file collisions with hash prefix."""
    work_root = tmp_path / "work"
    oracle_root = work_root / ".aurion" / "oracle"
    inbox = oracle_root / "inbox"
    archive_inbox = oracle_root / "archive" / "inbox"
    
    inbox.mkdir(parents=True, exist_ok=True)
    archive_inbox.mkdir(parents=True, exist_ok=True)
    
    # Create existing file in archive with same name
    existing_content = b'{"existing": "file"}'
    existing_path = archive_inbox / "resp_001.json.ingested"
    existing_path.write_bytes(existing_content)
    
    # Create processed file in inbox with same name
    new_content = b'{"new": "file"}'
    new_path = inbox / "resp_001.json.ingested"
    new_path.write_bytes(new_content)
    
    # Archive should handle collision with hash prefix
    _archive_oracle_files(work_root)
    
    # Original file should be moved
    assert not new_path.exists(), "Original file should be moved"
    
    # New file should have hash prefix in name (hash is computed from file bytes)
    new_hash = _sha256_hex(new_content)
    # Check if any file in archive has the hash prefix
    # Format: resp_001.json.{hash}.ingested (stem is "resp_001.json" for "resp_001.json.ingested")
    archived_files = list(archive_inbox.glob("resp_001.json.*.ingested"))
    assert len(archived_files) > 0, f"Should have archived file with hash prefix. Found: {list(archive_inbox.iterdir())}"
    
    # Find the file with hash prefix
    found = False
    for archived_file in archived_files:
        if new_hash[:12] in archived_file.name:
            assert archived_file.read_bytes() == new_content, "Content should match"
            found = True
            break
    assert found, f"Expected file with hash prefix {new_hash[:12]}. Found files: {[f.name for f in archived_files]}"
    
    # Existing file should remain unchanged
    assert existing_path.exists(), "Existing file should remain"


def test_oracle_archive_collision_outbox(tmp_path: Path) -> None:
    """Test that archive handles outbox request collisions with hash prefix."""
    work_root = tmp_path / "work"
    oracle_root = work_root / ".aurion" / "oracle"
    outbox = oracle_root / "outbox"
    archive_outbox = oracle_root / "archive" / "outbox"
    
    outbox.mkdir(parents=True, exist_ok=True)
    archive_outbox.mkdir(parents=True, exist_ok=True)
    
    # Create existing file in archive with same name
    existing_content = b'{"existing": "request"}'
    existing_path = archive_outbox / "req_001.json"
    existing_path.write_bytes(existing_content)
    
    # Create sent request in outbox with same name
    new_content = b'{"new": "request"}'
    new_path = outbox / "req_001.json"
    new_path.write_bytes(new_content)
    
    # Create .sent marker
    sent_marker = outbox / "req_001.json.sent"
    sent_marker.write_text("", encoding="utf-8")
    
    # Archive should handle collision with hash prefix
    _archive_oracle_files(work_root)
    
    # Original file should be moved
    assert not new_path.exists(), "Original file should be moved"
    
    # New file should have hash prefix in name (hash raw bytes, format: {stem}.{hash12}{suffix})
    new_hash = _sha256_hex(new_content)
    # Format: req_001.{hash12}.json (stem is "req_001", suffix is ".json")
    archived_files = list(archive_outbox.glob("req_001.*.json"))
    assert len(archived_files) > 0, f"Should have archived file with hash prefix. Found: {list(archive_outbox.iterdir())}"
    
    # Find the file with hash prefix
    found = False
    for archived_file in archived_files:
        if new_hash[:12] in archived_file.name:
            assert archived_file.read_bytes() == new_content, "Content should match"
            found = True
            break
    assert found, f"Expected file with hash prefix {new_hash[:12]}. Found files: {[f.name for f in archived_files]}"
    
    # Existing file should remain unchanged
    assert existing_path.exists(), "Existing file should remain"
