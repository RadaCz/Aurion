from __future__ import annotations

from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_region_omitted_when_disabled_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AURION_UI_TILE_REGION", raising=False)
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)
    seed_demo(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict)
        assert obj.get("ok") is True
        assert "region" not in obj


def test_tile_explain_region_present_when_enabled_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_UI_TILE_REGION", "1")
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)
    seed_demo(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st0, obj0, _hdrs0 = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st0 == 200
        assert isinstance(obj0, dict)
        region0 = obj0.get("region")
        assert isinstance(region0, dict)
        assert region0.get("schema") == "tile_region_v1"
        assert region0.get("region_id") == "R_0_0"

        st1, obj1, _hdrs1 = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=10&y=0",
        )
        assert st1 == 200
        assert isinstance(obj1, dict)
        region1 = obj1.get("region")
        assert isinstance(region1, dict)
        assert region1.get("region_id") == "R_1_0"
