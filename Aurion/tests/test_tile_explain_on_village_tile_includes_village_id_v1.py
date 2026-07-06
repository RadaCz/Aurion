from __future__ import annotations

from pathlib import Path

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir


def test_tile_explain_on_village_tile_includes_village_id_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        vid = obj.get("village_id")
        assert isinstance(vid, str) and vid.strip() != ""
        vhint = obj.get("village_state_hint")
        assert isinstance(vhint, dict)
        assert vhint.get("schema") == "village_state_hint_v1"
        assert isinstance(vhint.get("buildings"), dict)
