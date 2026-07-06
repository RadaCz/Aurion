from pathlib import Path

import pytest
pytestmark = [pytest.mark.gate]

from game.mvp.tick_runner import init_workdir

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

def test_open_beta_write_requires_session(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "p1", "type": "FOUND_VILLAGE", "payload": {}, "client_request_id": "r1"},
        )
        assert st == 403
        assert obj.get("error") == "unauthorized"

def test_session_binds_player_id_and_poisoned_token(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, start, _hdrs = http_json("127.0.0.1", port, "POST", "/api/game/session/start", body={"client": "web"})
        assert st == 200
        tok = str(start.get("session_token") or "")
        pid = str(start.get("player_id") or "")
        assert tok and pid

        # Mismatched player_id must be rejected.
        st2, obj2, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "other", "type": "FOUND_VILLAGE", "payload": {}, "client_request_id": "r2"},
            headers={"X-AURION-SESSION": tok},
        )
        assert st2 == 403
        assert obj2.get("error") == "unauthorized"

        # Poisoned token must be rejected.
        bad = tok[:-1] + ("x" if tok[-1:] != "x" else "y")
        st3, obj3, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={"player_id": pid, "type": "FOUND_VILLAGE", "payload": {}, "client_request_id": "r3"},
            headers={"X-AURION-SESSION": bad},
        )
        assert st3 == 403
        assert obj3.get("error") == "unauthorized"

def test_reset_requires_admin_token(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json("127.0.0.1", port, "POST", "/api/game/admin/season/reset", body={})
        assert st == 403
        assert obj.get("error") == "admin_token_required"
