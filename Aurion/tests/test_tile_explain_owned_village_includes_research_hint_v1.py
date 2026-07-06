from game.mvp.tick_runner import init_workdir
from game.mvp.demo_seed import seed_demo

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_owned_village_includes_research_hint_only_on_tile(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        # On owned village tile (default demo starts at 0,0)
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        vh = obj.get("village_state_hint") or {}
        assert isinstance(vh, dict)
        assert "research" in vh
        rh = vh.get("research")
        assert isinstance(rh, dict)
        assert rh.get("schema") == "research_hint_v1"
        assert isinstance(rh.get("options"), list)

        # Off-tile: must not leak research options
        st2, obj2, _hdrs2 = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=1&y=0",
        )
        assert st2 == 200
        vh2 = obj2.get("village_state_hint") or {}
        assert isinstance(vh2, dict)
        assert "research" not in vh2
