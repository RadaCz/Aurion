import hashlib
import hmac
import http.client
import json
import urllib.parse

import pytest
pytestmark = [pytest.mark.belief]

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.http_client import http_json as http_json_req

def _make_init_data(bot_token: str, user_obj: dict, extra: dict | None = None) -> str:
    """Create a valid Telegram WebApp initData string (deterministic for tests)."""
    payload = {
        "auth_date": "1700000000",
        "query_id": "AAEAAAEAAA",
        "user": json.dumps(user_obj, separators=(",", ":"), ensure_ascii=False),
    }
    if extra:
        payload.update(extra)

    pairs: list[str] = []
    for k in sorted(payload.keys()):
        pairs.append(f"{k}={payload[k]}")
    data_check_string = "\n".join(pairs).encode("utf-8")

    secret_key = hashlib.sha256(bot_token.encode("utf-8")).digest()
    calc_hash = hmac.new(secret_key, data_check_string, hashlib.sha256).hexdigest()

    payload_with_hash = dict(payload)
    payload_with_hash["hash"] = calc_hash
    return urllib.parse.urlencode(payload_with_hash)

@pytest.mark.t1
@pytest.mark.smoke
@pytest.mark.slow_io
def test_telegram_bootstrap_creates_player_after_tick(monkeypatch, tmp_path, http_host, start_game_api_server):
    """Player-belief E2E: Telegram miniapp opens -> bootstrap queues REGISTER -> next tick creates village."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "TEST_TOKEN")
    # In this test we only validate Telegram bootstrap path; keep other auth modes default.

    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    init_data = _make_init_data("TEST_TOKEN", {"id": 123, "first_name": "Alice", "username": "alice"})

    httpd, port = start_game_api_server(str(wd))
    try:
        # 1) Telegram bootstrap must return ok + derived player_id.
        st, obj, _hdrs = http_json_req(
            http_host,
            port,
            "POST",
            "/api/telegram/bootstrap",
            body=None,
            headers={"X-TG-InitData": init_data},
        )
        assert st == 200
        assert isinstance(obj, dict)
        assert obj.get("ok") is True
        assert obj.get("player_id") == "tg_123"
        assert isinstance(obj.get("session_token"), str) and obj.get("session_token")

        # 2) After next tick, player should exist and have a village.
        run_tick(str(wd), str(wd / "contract.json"))

        st2, prof, _hdrs = http_json_req(
            http_host,
            port,
            "GET",
            "/api/game/profile",
            body=None,
            headers={"X-TG-InitData": init_data},
        )
        assert st2 == 200
        assert isinstance(prof, dict)
        assert prof.get("player_id") == "tg_123"
        assert prof.get("registered") is True
        vid = str(prof.get("village_id") or "")
        assert vid
        # Belief signal: player has a location and a village id that can be shown in UI.
        assert isinstance(prof.get("x"), int)
        assert isinstance(prof.get("y"), int)
    finally:
        httpd.shutdown()
        httpd.server_close()
