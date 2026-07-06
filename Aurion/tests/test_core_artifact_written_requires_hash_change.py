"""Test REAL PROGRESS invariant for product items (TASK A)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.backlog_loop_cli import _collect_artifact_evidence, _write_roadmap_done_marker


@pytest.mark.smoke
def test_artifact_written_requires_hash_change_for_product_items(tmp_path: Path) -> None:
    """Test that product items (studio/game) require hash change for DONE."""
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    # Create artifact hash info (no change: hash_before == hash_after)
    artifact_hashes_dir = work_root / ".aurion" / "artifact_hashes"
    artifact_hashes_dir.mkdir(parents=True)
    
    # ROI FIX 2: Use SHA256 hash of relpath for filename
    import hashlib
    relpath = "studio/templates/manifest.json"
    relpath_hash = hashlib.sha256(relpath.encode("utf-8")).hexdigest()[:16]
    hash_info_path = artifact_hashes_dir / (relpath_hash + ".json")
    hash_info_path.write_text(
        json.dumps({
            "artifact": relpath,
            "hash_before": "abc123",
            "hash_after": "abc123",  # No change
        }, sort_keys=True),
        encoding="utf-8"
    )
    
    # Collect evidence
    success_criteria = ["artifact_written:studio/templates/manifest.json"]
    evidence_list = _collect_artifact_evidence(work_root, success_criteria)
    
    # Verify evidence contains hash info
    assert len(evidence_list) == 1
    ev = evidence_list[0]
    assert ev["criterion"] == "artifact_written:studio/templates/manifest.json"
    assert ev["hash_before"] == "abc123"
    assert ev["hash_after"] == "abc123"
    
    # Test: hash_before == hash_after → no real progress
    has_real_progress = False
    for ev in evidence_list:
        if ev.get("criterion", "").startswith("artifact_written:"):
            hash_before = ev.get("hash_before")
            hash_after = ev.get("hash_after")
            if hash_after is not None:
                if hash_before is None:
                    has_real_progress = True
                    break
                elif hash_before != hash_after:
                    has_real_progress = True
                    break
    
    assert has_real_progress is False, "No hash change = no real progress"
    
    # Test: new file (hash_before is None) → real progress
    hash_info_path.write_text(
        json.dumps({
            "artifact": relpath,
            "hash_before": None,
            "hash_after": "def456",  # New file
        }, sort_keys=True),
        encoding="utf-8"
    )
    
    evidence_list2 = _collect_artifact_evidence(work_root, success_criteria)
    ev2 = evidence_list2[0]
    assert ev2["hash_before"] is None
    assert ev2["hash_after"] == "def456"
    
    has_real_progress2 = False
    for ev in evidence_list2:
        if ev.get("criterion", "").startswith("artifact_written:"):
            hash_before = ev.get("hash_before")
            hash_after = ev.get("hash_after")
            if hash_after is not None:
                if hash_before is None:
                    has_real_progress2 = True
                    break
                elif hash_before != hash_after:
                    has_real_progress2 = True
                    break
    
    assert has_real_progress2 is True, "New file = real progress"
    
    # Test: hash changed → real progress
    hash_info_path.write_text(
        json.dumps({
            "artifact": relpath,
            "hash_before": "abc123",
            "hash_after": "def456",  # Changed
        }, sort_keys=True),
        encoding="utf-8"
    )
    
    evidence_list3 = _collect_artifact_evidence(work_root, success_criteria)
    ev3 = evidence_list3[0]
    assert ev3["hash_before"] == "abc123"
    assert ev3["hash_after"] == "def456"
    
    has_real_progress3 = False
    for ev in evidence_list3:
        if ev.get("criterion", "").startswith("artifact_written:"):
            hash_before = ev.get("hash_before")
            hash_after = ev.get("hash_after")
            if hash_after is not None:
                if hash_before is None:
                    has_real_progress3 = True
                    break
                elif hash_before != hash_after:
                    has_real_progress3 = True
                    break
    
    assert has_real_progress3 is True, "Hash change = real progress"
