from __future__ import annotations

from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _fetch_panel_dump(wd: Path) -> str:
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        return canonical_dumps(obj) + "\n"


def test_tile_explain_village_panel_deterministic_v1(tmp_path: Path) -> None:
    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir(parents=True, exist_ok=True)
    wd2.mkdir(parents=True, exist_ok=True)

    init_workdir(str(wd1), seed=1, season_length_ticks=60)
    init_workdir(str(wd2), seed=1, season_length_ticks=60)
    seed_demo(str(wd1))
    seed_demo(str(wd2))

    a = _fetch_panel_dump(wd1)
    b = _fetch_panel_dump(wd2)
    assert a == b
