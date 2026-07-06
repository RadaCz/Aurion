from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_beta_start_creates_guest_and_onboarding_state(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={"client":"web","version":"v168","desired_name":None})
        assert st == 200
        assert obj.get("ok") is True
        pid = obj.get("player_id")
        assert isinstance(pid, str) and pid.startswith("guest_")
        # apply one tick so REGISTER is processed
        contract = str(Path("game") / "contracts" / "game_contract_v0.json")
        run_tick(str(wd), contract)
    
        st2, me, _hdrs = http_json("127.0.0.1", port, "GET", f"/api/game/me?player_id={pid}")
        assert st2 == 200
        assert me.get("player_id") == pid
        assert me.get("village_id")
    
        st3, onb, _hdrs = http_json("127.0.0.1", port, "GET", f"/api/game/onboarding/state?player_id={pid}")
        assert st3 == 200
        assert onb.get("ok") is True
        assert onb.get("flow_id") == "onboarding_v1"
        assert isinstance(onb.get("step"), int)
