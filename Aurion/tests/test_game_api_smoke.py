import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.api]

from tests._helpers.http_client import http_json

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server

def test_game_api_health_and_status(tmp_path):
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json("127.0.0.1", port, "GET", "/api/health")
        assert st == 200
        # Compatibility: allow either legacy minimal payload or the richer schema.
        if obj != {"status": "ok"}:
            assert isinstance(obj, dict)
            assert obj.get("ok") is True
            assert isinstance(obj.get("service"), str) and obj.get("service")

        st, obj, _hdrs = http_json("127.0.0.1", port, "GET", "/api/game/status?player_id=alice")
        assert st == 200
        assert obj["tick"] == 0
        assert obj["village_id"] is None

def test_game_api_command_write(tmp_path):
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        # create a village via API command
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "alice", "type": "FOUND_VILLAGE", "payload": {"name": "Alpha"}, "client_request_id": "t_api_1"},
        )
        assert st == 200
        assert obj["status"] == "ok"

    # apply tick
    run_tick(str(wd), contract_path=contract)

    # status now should show a village
    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st, obj, _hdrs = http_json("127.0.0.1", port2, "GET", "/api/game/status?player_id=alice")
        assert st == 200
        assert obj["village_id"] is not None
