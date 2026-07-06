from __future__ import annotations

import json
import os
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_pvp_targets_top3_deterministic_v1(tmp_path: Path) -> None:
    """On owned village tile, pvp_targets surfaces top-3 enemy villages in deterministic order."""
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    # Ensure player's village has troops so CTAs are startable.
    vpath = wd / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vdoc["villages"]["v_001"]["troops"] = {"militia": 5}
    vpath.write_text(json.dumps(vdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    # Place player at own village (0,0).
    ppath = wd / "players.json"
    pdoc = json.loads(ppath.read_text(encoding="utf-8"))
    pdoc["players"]["tg_1"]["x"] = 0
    pdoc["players"]["tg_1"]["y"] = 0
    ppath.write_text(json.dumps(pdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    prev = os.environ.get("AURION_UI_PVP_TARGETS")
    os.environ["AURION_UI_PVP_TARGETS"] = "1"
    try:
        with start_game_api_server(workdir=str(wd)) as (_httpd, port):
            st, obj, _hdrs = http_json(
                "127.0.0.1",
                port,
                "GET",
                "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
            )
            assert st == 200
            assert isinstance(obj, dict) and bool(obj.get("ok"))
            pt = obj.get("pvp_targets")
            assert isinstance(pt, dict)
            assert pt.get("schema") == "tile_pvp_targets_v1"
            items = pt.get("items")
            assert isinstance(items, list)
            assert 1 <= len(items) <= 3

            # Deterministic order: distance asc, village_id asc.
            pairs = [(int(it.get("distance") or 0), str(it.get("village_id") or "")) for it in items if isinstance(it, dict)]
            assert pairs == sorted(pairs)

            # Startable CTAs are deterministic raid payloads.
            first = items[0]
            assert isinstance(first, dict)
            assert bool(first.get("can_start"))
            cta = first.get("cta")
            assert isinstance(cta, dict)
            assert cta.get("command_type") == "ATTACK"
            assert isinstance(cta.get("payload_b64"), str) and str(cta.get("payload_b64") or "")
    finally:
        if prev is None:
            os.environ.pop("AURION_UI_PVP_TARGETS", None)
        else:
            os.environ["AURION_UI_PVP_TARGETS"] = prev
