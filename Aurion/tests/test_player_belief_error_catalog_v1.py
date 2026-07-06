from __future__ import annotations

import json

import pytest
pytestmark = [pytest.mark.t1, pytest.mark.belief]

from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

def test_player_belief_errors_catalog_available(tmp_path, monkeypatch) -> None:
    """Player-belief: UI must be able to load the error catalog (no 404)."""
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        status, obj, _hdrs = http_json("127.0.0.1", port, "GET", "/api/game/errors")
        assert status == 200
        assert isinstance(obj, dict)
        assert "items" in obj
        assert isinstance(obj["items"], list)

        if obj["items"]:
            first = obj["items"][0]
            assert isinstance(first, dict)
            assert "code" in first
            assert "title" in first
