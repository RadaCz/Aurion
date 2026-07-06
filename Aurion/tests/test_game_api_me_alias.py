import pytest

pytestmark = [pytest.mark.api]

import json

from game.mvp.tick_runner import init_workdir

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

def test_game_me_alias_matches_doctor(tmp_path):
    """Web UI calls /api/game/me.

    Legacy route is /api/game/doctor.
    They must stay equivalent.
    """
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        player_id = "tg_123"
        st1, d1, _hdrs = http_json("127.0.0.1", port, "GET", f"/api/game/doctor?player_id={player_id}")
        assert st1 == 200
        assert isinstance(d1, dict)

        st2, d2, _hdrs = http_json("127.0.0.1", port, "GET", f"/api/game/me?player_id={player_id}")
        assert st2 == 200
        assert isinstance(d2, dict)

        # Compare only stable fields.
        keys = ["ok", "player_id", "tick", "has_village", "workdir", "reports_count", "inbox_cursor", "last_rejected"]
        for k in keys:
            assert d1.get(k) == d2.get(k), f"Mismatch on key {k}: doctor={d1.get(k)} me={d2.get(k)}"
