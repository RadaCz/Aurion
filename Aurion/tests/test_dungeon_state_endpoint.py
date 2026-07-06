"""Tests for /api/game/dungeons/state endpoint.

This module boots a single HTTP server instance and reuses it across tests.
The backing workdir is read-only for these tests.
"""

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.slow_io]

from tests._helpers.http_client import http_json

@pytest.fixture(scope="module")
def _dungeon_state_server(tmp_path_factory, start_game_api_server):
    wd = tmp_path_factory.mktemp("dungeon_state")

    world = {
        "schema": "world_v0",
        "tick": 100,
        "seed": 12345,
    }
    (wd / "world.json").write_text(json.dumps(world), encoding="utf-8")

    players = {
        "schema": "players_v0",
        "players": {"p1": {"id": "p1"}},
    }
    (wd / "players.json").write_text(json.dumps(players), encoding="utf-8")

    items = {
        "schema": "items_v1",
        "players": {"p1": {"fungible": {"key/dungeon_t2": 1}}},
    }
    (wd / "items.json").write_text(json.dumps(items), encoding="utf-8")

    httpd, port = start_game_api_server(str(wd))
    try:
        yield (Path(wd), int(port))
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()

def test_dungeon_state_endpoint_schema(_dungeon_state_server):
    """Test that /api/game/dungeons/state returns correct schema."""
    _, port = _dungeon_state_server
    st, data, _ = http_json("127.0.0.1", port, "GET", "/api/game/dungeons/state?player_id=p1&x=0&y=0")
    assert st == 200
    assert data.get("ok") is True
    assert data.get("schema") == "dungeon_state_v1"
    assert data.get("tick") == 100
    assert data.get("player_id") == "p1"
    assert "poi" in data
    assert "can_start" in data
    assert "requires" in data
    assert "command" in data
    assert "notes" in data

def test_dungeon_state_deterministic_command_id(_dungeon_state_server):
    """Test that command ID is deterministic (no timestamps)."""
    _, port = _dungeon_state_server
    path = "/api/game/dungeons/state?player_id=p1&x=5&y=-3"
    st1, data1, _ = http_json("127.0.0.1", port, "GET", path)
    st2, data2, _ = http_json("127.0.0.1", port, "GET", path)
    assert st1 == 200
    assert st2 == 200

    if data1.get("command") and data2.get("command"):
        assert data1["command"]["id"] == data2["command"]["id"]
        cmd_id = data1["command"]["id"]
        assert "dng_" in cmd_id
        assert "p1" in cmd_id or "100" in cmd_id
