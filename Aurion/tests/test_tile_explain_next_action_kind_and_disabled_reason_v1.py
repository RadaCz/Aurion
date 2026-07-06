from __future__ import annotations

import json
import os
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_next_action_kind_and_disabled_reason_wait_v1(tmp_path: Path) -> None:
    """Map next_action exposes kind + disabled_reason deterministically."""
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    # Force travel active.
    ppath = wd / "players.json"
    pdoc = json.loads(ppath.read_text(encoding="utf-8"))
    pdoc["players"]["tg_1"]["travel"] = {"active": True, "finish_tick": 10}
    ppath.write_text(json.dumps(pdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        na = obj.get("next_action")
        assert isinstance(na, dict)
        assert na.get("schema") == "tile_next_action_v1"
        assert na.get("kind") == "wait"
        assert not bool(na.get("can_start"))
        assert na.get("disabled_reason") == "travel_active"
