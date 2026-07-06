from __future__ import annotations

from pathlib import Path

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir


def test_tile_explain_off_tile_does_not_leak_upgrade_options_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=1&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        assert "village_upgrade_options" not in obj
