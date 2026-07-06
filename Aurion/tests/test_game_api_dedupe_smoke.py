import pytest

pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.api]

import json

from game.mvp.tick_runner import init_workdir

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

def test_game_api_dedupe_smoke(tmp_path):
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        body = {
            "player_id": "alice",
            "type": "FOUND_VILLAGE",
            "payload": {"name": "Alpha"},
            "client_request_id": "dup_1",
        }
        st1, obj1, _hdrs = http_json("127.0.0.1", port, "POST", "/api/game/command", body=body)
        assert st1 == 200
        assert obj1.get("status") == "ok"

        st2, obj2, _hdrs = http_json("127.0.0.1", port, "POST", "/api/game/command", body=body)
        assert st2 == 200
        assert obj2.get("status") == "ok"
        # Retry must return the same outcome/command_id, marked as deduped.
        assert obj2.get("deduped") is True
        assert obj2.get("command_id") == obj1.get("command_id")
        assert obj2.get("tick") == obj1.get("tick")

        # commands.jsonl should contain only one command
        lines = (wd / "commands.jsonl").read_text(encoding="utf-8").strip().splitlines()
        assert len([ln for ln in lines if ln.strip()]) == 1
