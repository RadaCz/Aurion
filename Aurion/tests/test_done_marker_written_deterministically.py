"""Test that done markers are written deterministically."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.backlog_loop_cli import _write_roadmap_done_marker


@pytest.mark.smoke
def test_done_marker_written_deterministically(tmp_path: Path) -> None:
    """Test that done marker is written with deterministic content."""
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    item_id = "ops-0001"
    cycle_completed = 5
    run_id = "factory_abc123"
    evidence = ["test_suite_pass", "artifact_written:.aurion/logs/studio.log"]
    
    # Write done marker
    _write_roadmap_done_marker(
        work_root=work_root,
        item_id=item_id,
        cycle_completed=cycle_completed,
        run_id=run_id,
        evidence=evidence,
    )
    
    # Verify marker exists
    marker_path = work_root / ".aurion" / "status" / "done" / f"{item_id}.json"
    assert marker_path.exists(), "Done marker should exist"
    
    # Verify content (deterministic)
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    assert marker["id"] == item_id
    assert marker["cycle_completed"] == cycle_completed
    assert marker["run_id"] == run_id
    # TASK A: evidence is now list of dicts (with hash info), not just strings
    evidence_list = marker.get("evidence", [])
    assert isinstance(evidence_list, list)
    # Check that criteria are present
    criteria = [ev.get("criterion") if isinstance(ev, dict) else ev for ev in evidence_list]
    assert "test_suite_pass" in criteria or any("test_suite_pass" in str(ev) for ev in evidence_list)
    assert any("artifact_written:.aurion/logs/studio.log" in str(ev) for ev in evidence_list)
    
    # Verify JSON is canonical (sorted keys)
    keys = list(marker.keys())
    assert keys == sorted(keys), "JSON keys must be sorted (deterministic)"
    
    # Verify re-serialization matches (deterministic format)
    re_serialized = json.dumps(marker, sort_keys=True, ensure_ascii=False, indent=2)
    assert re_serialized == marker_path.read_text(encoding="utf-8")


def test_done_marker_without_cycle(tmp_path: Path) -> None:
    """Test that done marker can be written without cycle_completed."""
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True)
    
    item_id = "ops-0002"
    run_id = "factory_def456"
    evidence = ["test_suite_pass"]
    
    # Write done marker without cycle
    _write_roadmap_done_marker(
        work_root=work_root,
        item_id=item_id,
        cycle_completed=None,
        run_id=run_id,
        evidence=evidence,
    )
    
    # Verify marker exists
    marker_path = work_root / ".aurion" / "status" / "done" / f"{item_id}.json"
    assert marker_path.exists()
    
    # Verify content (no cycle_completed field)
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    assert marker["id"] == item_id
    assert marker["run_id"] == run_id
    assert "cycle_completed" not in marker
