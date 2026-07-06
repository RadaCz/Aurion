import hashlib
import hmac
import json
import urllib.parse

import pytest
pytestmark = [pytest.mark.api]

from game.mvp.tick_runner import init_workdir
from tests._helpers.http_client import http_json

def _make_init_data(bot_token, user_obj, extra=None):
    payload = {
        "auth_date": "1700000000",
        "query_id": "AAEAAAEAAA",
        "user": json.dumps(user_obj, separators=(",", ":"), ensure_ascii=False),
    }
    if extra:
        payload.update(extra)

    pairs = []
    for k in sorted(payload.keys()):
        pairs.append(f"{k}={payload[k]}")
    data_check_string = "\n".join(pairs).encode("utf-8")

    secret_key = hashlib.sha256(bot_token.encode("utf-8")).digest()
    calc_hash = hmac.new(secret_key, data_check_string, hashlib.sha256).hexdigest()

    payload_with_hash = dict(payload)
    payload_with_hash["hash"] = calc_hash
    return urllib.parse.urlencode(payload_with_hash)

def test_api_requires_initdata_when_enabled(monkeypatch, tmp_path, http_host, start_game_api_server):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "1")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "0")

    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    httpd, port = start_game_api_server(str(wd))
    try:
        st, obj, _hdrs = http_json(
            http_host,
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "alice", "type": "FOUND_VILLAGE", "payload": {"name": "Alpha"}, "client_request_id": "t_req_1"},
        )
        assert st == 403
        assert isinstance(obj, dict)
        assert "error" in obj
    finally:
        httpd.shutdown()
        httpd.server_close()

def test_api_accepts_valid_initdata(monkeypatch, tmp_path, http_host, start_game_api_server):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "1")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "0")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "TEST_TOKEN")

    init_data = _make_init_data("TEST_TOKEN", {"id": 123, "first_name": "Alice"})

    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    httpd, port = start_game_api_server(str(wd))
    try:
        st, obj, _hdrs = http_json(
            http_host,
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "tg_123", "type": "FOUND_VILLAGE", "payload": {"name": "Alpha"}, "client_request_id": "t_req_2"},
            headers={"X-TG-InitData": init_data},
        )
        assert st == 200
        assert obj["status"] in ("ok", "ignored")
    finally:
        httpd.shutdown()
        httpd.server_close()
