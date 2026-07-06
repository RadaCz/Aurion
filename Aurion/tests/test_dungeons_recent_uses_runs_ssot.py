"""Tests for /api/game/dungeons/recent using dungeon_runs.json SSOT."""

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.slow_io]

from tests._helpers.http_client import http_json

def test_dungeons_recent_uses_runs_ssot(tmp_path: Path, start_game_api_server):
    """Test that /api/game/dungeons/recent reads from dungeon_runs.json (SSOT)."""
    wd = tmp_path

    # Create world.json
    world = {"schema": "world_v0", "tick": 100, "seed": 12345}
    (wd / "world.json").write_text(json.dumps(world, sort_keys=True) + "\n", encoding="utf-8")

    # Create players.json
    players = {
        "schema": "players_v0",
        "players": {"p1": {"id": "p1"}, "p2": {"id": "p2"}},
    }
    (wd / "players.json").write_text(json.dumps(players, sort_keys=True) + "\n", encoding="utf-8")

    # Create dungeon_runs.json with 3 runs (SSOT)
    runs = {
        "schema": "dungeon_runs_v1",
        "runs": {
            "run_p1_5_-3": {
                "run_id": "run_p1_5_-3",
                "player_id": "p1",
                "poi_id": "dng_5_-3",
                "x": 5,
                "y": -3,
                "tier": 2,
                "room": 3,
                "status": "CLEARED",
                "started_tick": 90,
                "ended_tick": 95,
                "event_id": "battle_001",
                "winner": "attacker",
                "outcome": "win",
            },
            "run_p1_10_10": {
                "run_id": "run_p1_10_10",
                "player_id": "p1",
                "poi_id": "dng_10_10",
                "x": 10,
                "y": 10,
                "tier": 3,
                "room": 3,
                "status": "FAILED",
                "started_tick": 80,
                "ended_tick": 85,
                "event_id": "battle_002",
                "winner": "defender",
                "outcome": "loss",
            },
            "run_p2_0_0": {
                "run_id": "run_p2_0_0",
                "player_id": "p2",
                "poi_id": "dng_0_0",
                "x": 0,
                "y": 0,
                "tier": 1,
                "room": 3,
                "status": "CLEARED",
                "started_tick": 70,
                "ended_tick": 75,
                "event_id": "battle_003",
                "winner": "attacker",
                "outcome": "win",
            },
        },
    }
    (wd / "dungeon_runs.json").write_text(json.dumps(runs, sort_keys=True) + "\n", encoding="utf-8")

    httpd, port = start_game_api_server(wd)
    try:
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/dungeons/recent?player_id=p1&limit=10",
            timeout_seconds=3,
        )
        assert st == 200

        assert data.get("ok") is True
        items = data["items"]
        assert len(items) == 2

        # Sorting: ended_tick desc, then run_id asc
        assert items[0]["tick"] == 95
        assert items[0]["run_id"] == "run_p1_5_-3"
        assert items[0]["dungeon_tier"] == 2
        assert items[0]["x"] == 5
        assert items[0]["y"] == -3
        assert items[0]["winner"] == "attacker"
        assert items[0]["poi_id"] == "dng_5_-3"

        assert items[1]["tick"] == 85
        assert items[1]["run_id"] == "run_p1_10_10"
        assert items[1]["dungeon_tier"] == 3
        assert items[1]["x"] == 10
        assert items[1]["y"] == 10
        assert items[1]["winner"] == "defender"
        assert items[1]["poi_id"] == "dng_10_10"

        # Required fields
        for item in items:
            assert "run_id" in item
            assert "event_id" in item
            assert "tick" in item
            assert "dungeon_tier" in item
            assert "dungeon_room" in item
            assert "x" in item
            assert "y" in item
            assert "winner" in item
            assert "poi_id" in item
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()
