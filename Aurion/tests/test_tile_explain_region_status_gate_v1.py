from __future__ import annotations

import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_region_status_omitted_when_disabled_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AURION_UI_TILE_REGION_STATUS", raising=False)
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
        assert "region_status" not in obj


def test_tile_explain_region_status_present_when_enabled_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_UI_TILE_REGION_OWNER", "1")
    monkeypatch.setenv("AURION_UI_TILE_REGION_STATUS", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)
    seed_demo(wd)

    # Seed alliances so relation can be computed.
    alliances_p = wd / "alliances.json"
    alliances_doc = {
        "schema": "alliances_v0",
        "alliances": {},
        "member_of": {"tg_1": "A", "tg_2": "B"},
    }
    alliances_p.write_text(json.dumps(alliances_doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict)
        rs = obj.get("region_status")
        assert isinstance(rs, dict)
        assert rs.get("schema") == "tile_region_status_v1"
        assert rs.get("status") == "controller"
        assert rs.get("badge")
        assert rs.get("human_hint")
