import pytest

pytestmark = [pytest.mark.determinism]

import json

from game.mvp.tick_runner import init_workdir

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

def test_map_endpoint_deterministic(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st1, obj1, _hdrs = http_json("127.0.0.1", port, "GET", "/api/game/map?cx=0&cy=0&r=3")
        st2, obj2, _hdrs = http_json("127.0.0.1", port, "GET", "/api/game/map?cx=0&cy=0&r=3")
        assert st1 == 200 and st2 == 200
        assert obj1["r"] == obj2["r"] == 3
        assert obj1["tiles"] == obj2["tiles"]
