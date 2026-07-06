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
def test_telegram_bootstrap_then_build_command_creates_visible_state(monkeypatch, tmp_path, http_host, start_game_api_server):
    """Player-belief v2: Telegram bootstrap -> tick -> VILLAGE_BUILD_START command -> tick -> state shows queued/build effect."""
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "1")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "0")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "TEST_TOKEN")

    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    init_data = _make_init_data("TEST_TOKEN", {"id": 123, "first_name": "Alice", "username": "alice"})

    httpd, port = start_game_api_server(str(wd))
    try:
        st, obj, _hdrs = http_json_req(http_host, port, "POST", "/api/telegram/bootstrap", body=None, headers={"X-TG-InitData": init_data})
        assert st == 200
        assert isinstance(obj, dict)
        assert obj.get("ok") is True
        assert obj.get("player_id") == "tg_123"

        # Tick applies the queued REGISTER from bootstrap.
        run_tick(str(wd), str(wd / "contract.json"))

        st2, prof, _hdrs = http_json_req(http_host, port, "GET", "/api/game/profile", body=None, headers={"X-TG-InitData": init_data})
        assert st2 == 200
        assert isinstance(prof, dict)
        assert prof.get("player_id") == "tg_123"
        assert prof.get("registered") is True
        village_id = str(prof.get("village_id") or "").strip()
        assert village_id

        # Submit a deterministic VILLAGE_BUILD_START command via the same initData auth.
        cmd = {
            "player_id": "tg_123",
            "type": "VILLAGE_BUILD_START",
            "payload": {"village_id": village_id, "building": "hq"},
            "client_request_id": "tgmsg_123_build_hq_1",
        }
        st3, r, _hdrs = http_json_req(http_host, port, "POST", "/api/game/command", body=cmd, headers={"X-TG-InitData": init_data})
        assert st3 == 200
        assert isinstance(r, dict)
        assert r.get("status") in ("ok", "ignored")

        # Next tick must process at least one command.
        before_world = json.loads((wd / "world.json").read_text("utf-8"))
        before_cursor = int((before_world.get("cursors") or {}).get("commands_cursor") or 0)
        res = run_tick(str(wd), str(wd / "contract.json"))
        commands_processed = int((res or {}).get("commands_processed") or 0)
        assert commands_processed >= 1

        after_world = json.loads((wd / "world.json").read_text("utf-8"))
        after_cursor = int((after_world.get("cursors") or {}).get("commands_cursor") or 0)
        assert after_cursor >= before_cursor

        # Belief signal: either a build queue entry exists or HQ level increased.
        vdoc = json.loads((wd / "villages.json").read_text("utf-8"))
        vv = (vdoc.get("villages") or {}).get(village_id)
        assert isinstance(vv, dict)
        b = vv.get("buildings")
        q = vv.get("build_queue")
        has_queue = isinstance(q, list) and len(q) >= 1
        hq_level = 0
        if isinstance(b, dict):
            try:
                hq_level = int(b.get("hq") or 0)
            except (TypeError, ValueError):
                hq_level = 0
        assert has_queue or (hq_level >= 1)
    finally:
        httpd.shutdown()
        httpd.server_close()
