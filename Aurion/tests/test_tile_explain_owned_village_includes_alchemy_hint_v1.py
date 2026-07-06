from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_owned_village_includes_alchemy_hint_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    seed_demo(str(wd))

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json("127.0.0.1", port, "GET", "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0")
        assert st == 200
        tile = obj
        vsh = tile.get("village_state_hint")
        assert isinstance(vsh, dict)
        assert isinstance(vsh.get("alchemy"), dict)
        ah = vsh.get("alchemy")
        assert ah.get("schema") == "alchemy_hint_v1"
        assert isinstance(ah.get("options"), list)

        # no-leak: other tile must not include alchemy hint
        st2, obj2, _hdrs2 = http_json("127.0.0.1", port, "GET", "/api/game/map/tile_explain?player_id=tg_1&x=1&y=0")
        assert st2 == 200
        vsh2 = obj2.get("village_state_hint")
        if isinstance(vsh2, dict):
            assert "alchemy" not in vsh2
