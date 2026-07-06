"""Test game export lock guard for append-only (GAME EXPORT HARDENING V1.2.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from game.mvp.product_exports_v1 import export_game_product_artifacts_v1


@pytest.mark.smoke
def test_game_export_lock_guard(tmp_path: Path) -> None:
    """Test that lock guard prevents concurrent append operations."""
    repo_root = tmp_path / "repo"
    workdir = tmp_path / "workdir"
    repo_root.mkdir()
    workdir.mkdir()
    
    # Create valid game state
    world = {"tick": 1}
    (workdir / "world.json").write_text(json.dumps(world, sort_keys=True), encoding="utf-8")
    
    events = [
        {"event_id": "e1", "type": "tick", "tick": 1},
    ]
    (workdir / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    
    # Create lock file before export
    lock_path = workdir / "ops" / "game_out_export.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text("", encoding="utf-8")
    
    # Export (should skip append due to lock)
    result = export_game_product_artifacts_v1(repo_root=str(repo_root), workdir=str(workdir))
    
    # Verify tick_events.jsonl was not written (lock held)
    out_dir = repo_root / "game" / "out"
    tick_events_path = out_dir / "tick_events.jsonl"
    
    # Should not exist or be empty (append was skipped)
    if tick_events_path.exists():
        content = tick_events_path.read_text(encoding="utf-8")
        assert len(content.strip()) == 0, "tick_events.jsonl should be empty (append skipped)"
    
    # Verify audit log contains EXPORT_LOCK_HELD event
    audit_path = workdir / "ops" / "game_export_errors.jsonl"
    assert audit_path.exists(), "Audit log should exist"
    
    audit_lines = [ln.strip() for ln in audit_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(audit_lines) > 0, "Audit log should contain lock event"
    
    # Find EXPORT_LOCK_HELD event
    lock_events = [json.loads(ln) for ln in audit_lines if json.loads(ln).get("code") == "EXPORT_LOCK_HELD"]
    assert len(lock_events) > 0, "Should have EXPORT_LOCK_HELD event"
    
    lock_event = lock_events[0]
    assert lock_event["artifact"] == "tick_events.jsonl"
    assert lock_event["tick"] == 1


def test_game_export_lock_release(tmp_path: Path) -> None:
    """Test that lock is released after export."""
    repo_root = tmp_path / "repo"
    workdir = tmp_path / "workdir"
    repo_root.mkdir()
    workdir.mkdir()
    
    # Create valid game state
    world = {"tick": 1}
    (workdir / "world.json").write_text(json.dumps(world, sort_keys=True), encoding="utf-8")
    
    events = [
        {"event_id": "e1", "type": "tick", "tick": 1},
    ]
    (workdir / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    
    # Export (should acquire and release lock)
    result = export_game_product_artifacts_v1(repo_root=str(repo_root), workdir=str(workdir))
    
    # Verify lock was released
    lock_path = workdir / "ops" / "game_out_export.lock"
    assert not lock_path.exists(), "Lock should be released after export"
    
    # Verify tick_events.jsonl was written
    out_dir = repo_root / "game" / "out"
    tick_events_path = out_dir / "tick_events.jsonl"
    assert tick_events_path.exists(), "tick_events.jsonl should exist"
    
    # Second export should succeed (lock released)
    events2 = events + [{"event_id": "e2", "type": "tick", "tick": 2}]
    (workdir / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events2) + "\n", encoding="utf-8")
    world["tick"] = 2
    (workdir / "world.json").write_text(json.dumps(world, sort_keys=True), encoding="utf-8")
    
    result2 = export_game_product_artifacts_v1(repo_root=str(repo_root), workdir=str(workdir))
    assert len(result2["errors"]) == 0, "Second export should succeed"
    
    # Verify lock was released again
    assert not lock_path.exists(), "Lock should be released after second export"
