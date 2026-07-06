"""Test game product exports v1 (GAME PRODUCT AUTONOMY V1.2)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from game.mvp.product_exports_v1 import export_game_product_artifacts_v1


@pytest.mark.smoke
def test_export_game_product_artifacts_v1(tmp_path: Path) -> None:
    """Test export_game_product_artifacts_v1 creates all expected files."""
    repo_root = tmp_path / "repo"
    workdir = tmp_path / "workdir"
    repo_root.mkdir()
    workdir.mkdir()
    
    # Create test game state files
    world = {
        "tick": 42,
        "season_id": "season_1",
        "season_tick": 10,
        "season_start_tick": 0,
        "season_length_ticks": 100,
    }
    (workdir / "world.json").write_text(json.dumps(world, sort_keys=True), encoding="utf-8")
    
    players = {
        "player1": {"id": "player1", "name": "Alice"},
        "player2": {"id": "player2", "name": "Bob"},
    }
    (workdir / "players.json").write_text(json.dumps(players, sort_keys=True), encoding="utf-8")
    
    villages = {
        "v1": {
            "id": "v1",
            "resources": {"wood": 100, "clay": 50, "iron": 25, "food": 200},
        },
        "v2": {
            "id": "v2",
            "resources": {"wood": 150, "clay": 75, "iron": 30, "food": 250},
        },
    }
    (workdir / "villages.json").write_text(json.dumps(villages, sort_keys=True), encoding="utf-8")
    
    events = [
        {"event_id": "e1", "type": "tick", "tick": 40},
        {"event_id": "e2", "type": "tick", "tick": 41},
        {"event_id": "e3", "type": "tick", "tick": 42},
    ]
    (workdir / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    
    # Export
    result = export_game_product_artifacts_v1(repo_root=str(repo_root), workdir=str(workdir))
    
    # Verify result
    assert "written" in result
    assert "errors" in result
    assert len(result["errors"]) == 0, f"Should have no errors: {result['errors']}"
    
    # Verify files exist
    out_dir = repo_root / "game" / "out"
    assert (out_dir / "tick_snapshot.json").exists()
    assert (out_dir / "tick_events.jsonl").exists()
    assert (out_dir / "economy_snapshot.json").exists()
    assert (out_dir / "season_export.json").exists()
    assert (out_dir / "diagnostics.json").exists()
    
    # Verify tick_snapshot.json content
    snapshot = json.loads((out_dir / "tick_snapshot.json").read_text(encoding="utf-8"))
    assert snapshot["tick"] == 42
    assert snapshot["counts"]["players"] == 2
    assert snapshot["counts"]["villages"] == 2
    assert snapshot["counts"]["events_lines"] == 3
    assert "world_hash" in snapshot
    
    # Verify tick_events.jsonl (append-only)
    events_content = (out_dir / "tick_events.jsonl").read_text(encoding="utf-8")
    events_lines = [ln.strip() for ln in events_content.splitlines() if ln.strip()]
    assert len(events_lines) == 3
    
    # Verify economy_snapshot.json
    economy = json.loads((out_dir / "economy_snapshot.json").read_text(encoding="utf-8"))
    assert economy["tick"] == 42
    assert economy["sum_resources"]["wood"] == 250
    assert economy["villages_count"] == 2
    
    # Verify diagnostics.json
    diagnostics = json.loads((out_dir / "diagnostics.json").read_text(encoding="utf-8"))
    assert diagnostics["last_tick"] == 42
    assert diagnostics["file_existence"]["world.json"] is True
    assert diagnostics["file_existence"]["players.json"] is True
    assert diagnostics["file_existence"]["villages.json"] is True
    assert diagnostics["file_existence"]["events.jsonl"] is True


def test_export_tick_events_append_only(tmp_path: Path) -> None:
    """Test that tick_events.jsonl is append-only via offset."""
    repo_root = tmp_path / "repo"
    workdir = tmp_path / "workdir"
    repo_root.mkdir()
    workdir.mkdir()
    
    # Create initial events
    events1 = [
        {"event_id": "e1", "type": "tick", "tick": 1},
        {"event_id": "e2", "type": "tick", "tick": 2},
    ]
    (workdir / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events1) + "\n", encoding="utf-8")
    
    world = {"tick": 2}
    (workdir / "world.json").write_text(json.dumps(world, sort_keys=True), encoding="utf-8")
    
    # First export
    result1 = export_game_product_artifacts_v1(repo_root=str(repo_root), workdir=str(workdir))
    assert len(result1["errors"]) == 0
    
    out_dir = repo_root / "game" / "out"
    events_content1 = (out_dir / "tick_events.jsonl").read_text(encoding="utf-8")
    events_lines1 = [ln.strip() for ln in events_content1.splitlines() if ln.strip()]
    assert len(events_lines1) == 2
    
    # Add more events
    events2 = events1 + [
        {"event_id": "e3", "type": "tick", "tick": 3},
        {"event_id": "e4", "type": "tick", "tick": 4},
    ]
    (workdir / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events2) + "\n", encoding="utf-8")
    world["tick"] = 4
    (workdir / "world.json").write_text(json.dumps(world, sort_keys=True), encoding="utf-8")
    
    # Second export (should append only new lines)
    result2 = export_game_product_artifacts_v1(repo_root=str(repo_root), workdir=str(workdir))
    assert len(result2["errors"]) == 0
    
    events_content2 = (out_dir / "tick_events.jsonl").read_text(encoding="utf-8")
    events_lines2 = [ln.strip() for ln in events_content2.splitlines() if ln.strip()]
    assert len(events_lines2) == 4, "Should append new events, not replace"
    
    # Verify offset file
    offset_file = workdir / "ops" / "game_out_offsets.json"
    assert offset_file.exists()
    offset_data = json.loads(offset_file.read_text(encoding="utf-8"))
    assert offset_data["events_last_line"] == 4
