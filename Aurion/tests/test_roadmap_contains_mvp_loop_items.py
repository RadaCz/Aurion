"""Test that roadmap contains MVP loop items game-0021..0023."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def roadmap_path():
    """Return path to roadmap_v3.json."""
    repo_root = Path(__file__).resolve().parents[1]
    return repo_root / "roadmaps" / "roadmap_v3.json"


@pytest.fixture
def roadmap_data(roadmap_path):
    """Load roadmap data."""
    with open(roadmap_path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_roadmap_contains_mvp_loop_items(roadmap_data):
    """Test that roadmap contains game-0021..0023 with correct structure."""
    items = roadmap_data.get("items", [])
    items_by_id = {item.get("id"): item for item in items if isinstance(item, dict)}
    
    # Check game-0021
    item_21 = items_by_id.get("game-0021")
    assert item_21 is not None, "game-0021 must exist in roadmap"
    assert item_21.get("bucket") == "game", "game-0021 bucket must be 'game'"
    assert item_21.get("priority") == 5, "game-0021 priority must be 5"
    depends_on_21 = item_21.get("depends_on", [])
    assert "game-0020" in depends_on_21, "game-0021 depends_on must contain game-0020"
    success_criteria_21 = item_21.get("success_criteria", [])
    assert "artifact_written:game/out/pve_last_run.json" in success_criteria_21, "game-0021 must have artifact_written:game/out/pve_last_run.json"
    assert len([c for c in success_criteria_21 if c.startswith("artifact_written:")]) == 1, "game-0021 must have exactly one artifact_written"
    forbidden_21 = item_21.get("forbidden", [])
    assert "aurion_core/" in forbidden_21, "game-0021 forbidden must contain aurion_core/"
    
    # Check game-0022
    item_22 = items_by_id.get("game-0022")
    assert item_22 is not None, "game-0022 must exist in roadmap"
    assert item_22.get("bucket") == "game", "game-0022 bucket must be 'game'"
    assert item_22.get("priority") == 5, "game-0022 priority must be 5"
    depends_on_22 = item_22.get("depends_on", [])
    assert "game-0020" in depends_on_22, "game-0022 depends_on must contain game-0020"
    success_criteria_22 = item_22.get("success_criteria", [])
    assert "artifact_written:game/out/pvp_last_raid.json" in success_criteria_22, "game-0022 must have artifact_written:game/out/pvp_last_raid.json"
    assert len([c for c in success_criteria_22 if c.startswith("artifact_written:")]) == 1, "game-0022 must have exactly one artifact_written"
    forbidden_22 = item_22.get("forbidden", [])
    assert "aurion_core/" in forbidden_22, "game-0022 forbidden must contain aurion_core/"
    
    # Check game-0023
    item_23 = items_by_id.get("game-0023")
    assert item_23 is not None, "game-0023 must exist in roadmap"
    assert item_23.get("bucket") == "game", "game-0023 bucket must be 'game'"
    assert item_23.get("priority") == 5, "game-0023 priority must be 5"
    depends_on_23 = item_23.get("depends_on", [])
    assert "game-0020" in depends_on_23, "game-0023 depends_on must contain game-0020"
    success_criteria_23 = item_23.get("success_criteria", [])
    assert "artifact_written:game/out/market_snapshot.json" in success_criteria_23, "game-0023 must have artifact_written:game/out/market_snapshot.json"
    assert len([c for c in success_criteria_23 if c.startswith("artifact_written:")]) == 1, "game-0023 must have exactly one artifact_written"
    forbidden_23 = item_23.get("forbidden", [])
    assert "aurion_core/" in forbidden_23, "game-0023 forbidden must contain aurion_core/"
