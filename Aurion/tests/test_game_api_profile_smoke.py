import pytest

pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.api]

import json

from game.mvp.tick_runner import init_workdir

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

def test_game_profile_smoke_allows_unregistered_or_coords(tmp_path):
    """Mini app calls /api/game/profile.

    In a fresh workdir the player might be unregistered (404) — that's OK.
    After registration it should return coords (200) — also OK.
    This test ensures the route doesn't disappear during refactors.
    """
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        player_id = "tg_123"
        status, data, _hdrs = http_json("127.0.0.1", port, "GET", f"/api/game/profile?player_id={player_id}")
        assert status in (200, 404)
        assert isinstance(data, dict)
        if status == 404:
            # Stable error for unregistered user.
            assert data.get("error") in ("player_not_registered", "missing_player_id")
        else:
            # Registered profile must have coords.
            assert data.get("player_id") == player_id
            assert "x" in data and "y" in data
