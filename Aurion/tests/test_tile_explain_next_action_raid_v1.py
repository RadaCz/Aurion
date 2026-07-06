from __future__ import annotations

import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_next_action_raid_v1(tmp_path: Path) -> None:
    """Map-first PvP: on enemy village tile, next_action surfaces Raid CTA (deterministic)."""
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    # Place player on NPC-owned village tile (5,0) to enable local actions.
    ppath = wd / "players.json"
    pdoc = json.loads(ppath.read_text(encoding="utf-8"))
    pdoc["players"]["tg_1"]["x"] = 5
    pdoc["players"]["tg_1"]["y"] = 0
    ppath.write_text(json.dumps(pdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    # Ensure player's village has troops so deterministic payload can be built.
    vpath = wd / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vdoc["villages"]["v_001"]["troops"] = {"militia": 3}
    vpath.write_text(json.dumps(vdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=5&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        na = obj.get("next_action")
        assert isinstance(na, dict)
        assert na.get("schema") == "tile_next_action_v1"
        assert na.get("title") == "Raid"
        assert bool(na.get("can_start"))
        cta = na.get("cta")
        assert isinstance(cta, dict)
        assert cta.get("command_type") == "ATTACK"
        assert isinstance(cta.get("payload_b64"), str) and str(cta.get("payload_b64") or "")
