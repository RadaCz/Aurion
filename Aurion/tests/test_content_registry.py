"""KROK 83: Test content registry - dungeon rooms and expedition scenes."""

from __future__ import annotations

import json
from pathlib import Path


def test_dungeon_rooms_v1_valid():
    """Test dungeon_rooms_v1.json is valid JSON with schema v1."""
    repo_root = Path(__file__).resolve().parents[1]
    rooms_file = repo_root / "game" / "content" / "dungeon_rooms_v1.json"
    
    assert rooms_file.exists(), f"dungeon_rooms_v1.json not found at {rooms_file}"
    
    with open(rooms_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    assert isinstance(data, dict), "dungeon_rooms_v1.json must be a dict"
    assert data.get("schema") == "dungeon_rooms_v1", "schema must be dungeon_rooms_v1"
    assert data.get("schema_version") == 1, "schema_version must be 1"
    assert "rooms" in data, "must have 'rooms' key"
    
    rooms = data.get("rooms", {})
    assert isinstance(rooms, dict), "rooms must be a dict"
    
    # Check for duplicate IDs
    room_ids = []
    for room_id, room_data in rooms.items():
        assert isinstance(room_data, dict), f"room {room_id} must be a dict"
        assert room_data.get("id") == room_id, f"room {room_id} id mismatch"
        room_ids.append(room_id)
    
    assert len(room_ids) == len(set(room_ids)), "duplicate room IDs found"


def test_expedition_scenes_v1_valid():
    """Test expedition_scenes_v1.json is valid JSON with schema v1."""
    repo_root = Path(__file__).resolve().parents[1]
    scenes_file = repo_root / "game" / "content" / "expedition_scenes_v1.json"
    
    assert scenes_file.exists(), f"expedition_scenes_v1.json not found at {scenes_file}"
    
    with open(scenes_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    assert isinstance(data, dict), "expedition_scenes_v1.json must be a dict"
    assert data.get("schema") == "expedition_scenes_v1", "schema must be expedition_scenes_v1"
    assert data.get("schema_version") == 1, "schema_version must be 1"
    assert "scenes" in data, "must have 'scenes' key"
    
    scenes = data.get("scenes", [])
    assert isinstance(scenes, list), "scenes must be a list"
    
    # Check for duplicate IDs
    scene_ids = []
    for scene in scenes:
        assert isinstance(scene, dict), "scene must be a dict"
        scene_id = scene.get("id")
        assert scene_id, "scene must have 'id'"
        assert scene_id not in scene_ids, f"duplicate scene ID: {scene_id}"
        scene_ids.append(scene_id)
