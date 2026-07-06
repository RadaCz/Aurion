"""Tests for dungeon run command when disabled via world_config."""

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.slow_io]

from tests._helpers.http_client import http_json

def test_dungeon_run_disabled_via_config(tmp_path: Path, start_game_api_server):
    """State endpoint shows can_start=False when dungeon.run_enabled=False."""
    wd = tmp_path

    (wd / "world.json").write_text(
        json.dumps({"schema": "world_v0", "tick": 100, "seed": 12345}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (wd / "world_config.json").write_text(
        json.dumps({"schema": "world_config_v1", "dungeon": {"run_enabled": False}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (wd / "players.json").write_text(
        json.dumps({"schema": "players_v0", "players": {"p1": {"id": "p1"}}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    httpd, port = start_game_api_server(wd)
    try:
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/dungeons/state?player_id=p1&x=0&y=0",
            timeout_seconds=3,
        )
        assert st == 200

        assert data.get("ok") is True
        assert data.get("schema") == "dungeon_state_v1"
        assert data.get("can_start") is False
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()
