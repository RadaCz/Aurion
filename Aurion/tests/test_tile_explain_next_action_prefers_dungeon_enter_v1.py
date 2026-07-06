from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _register_player(*, port: int, player_id: str, x: int, y: int, client_request_id: str) -> None:
    st, _, _hdrs = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/register",
        body={
            "player_id": player_id,
            "nickname": player_id,
            "village_name": f"V_{player_id}",
            "x": int(x),
            "y": int(y),
            "client_request_id": client_request_id,
        },
    )
    assert st == 202


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int) -> dict:
    st, data, _hdrs = http_json(
        "127.0.0.1",
        port,
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


def _find_any_dungeon_xy(*, seed: int, radius: int) -> tuple[int, int, int]:
    seed_s = str(int(seed))
    r = int(radius)
    for y in range(-r, r + 1):
        for x in range(-r, r + 1):
            t = get_tile(int(x), int(y), seed_s)
            if not isinstance(t, dict):
                continue
            poi = t.get("poi")
            if not isinstance(poi, dict):
                continue
            if str(poi.get("type") or "") != "dungeon":
                continue
            try:
                tier = int(poi.get("tier") or 0)
            except (TypeError, ValueError):
                tier = 0
            if tier >= 1:
                return (int(x), int(y), int(tier))
    raise AssertionError("NO_DUNGEON_FOUND_IN_RADIUS")


def test_tile_explain_next_action_prefers_dungeon_enter_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Register at a normal tile (village spawn), then locate a dungeon nearby.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="reg_1")
    run_tick(str(wd), contract_path=contract)

    # Find a dungeon tile near the village.
    vdoc = json.loads((wd / "villages.json").read_text("utf-8"))
    cx, cy = 0, 0
    for _, vv in (vdoc.get("villages") or {}).items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == "p1":
            cx, cy = int(vv.get("x") or 0), int(vv.get("y") or 0)
            break
    found = None
    tier = 1
    for dx in range(-20, 21):
        for dy in range(-20, 21):
            x2, y2 = cx + dx, cy + dy
            t = get_tile(int(x2), int(y2), "1")
            if isinstance(t, dict) and isinstance(t.get("poi"), dict) and str(t["poi"].get("type") or "") == "dungeon":
                found = (int(x2), int(y2))
                try:
                    tier = int(t["poi"].get("tier") or 1)
                except (TypeError, ValueError):
                    tier = 1
                break
        if found:
            break
    assert found is not None
    x, y = found

    # Teleport the player onto the dungeon tile in SSOT for this projection-only test.
    pdoc = json.loads((wd / "players.json").read_text("utf-8"))
    players = pdoc.get("players")
    assert isinstance(players, dict) and "p1" in players
    prec = players["p1"]
    assert isinstance(prec, dict)
    prec["x"] = int(x)
    prec["y"] = int(y)
    (wd / "players.json").write_text(json.dumps(pdoc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # If this dungeon tier requires a key, give the player a key in items.json (SSOT used by tile_explain gating).
    if int(tier) >= 3:
        items_p = wd / "items.json"
        items_doc = {
            "schema": "items_v0",
            "schema_version": 1,
            "players": {"p1": {"items": {"key/dungeon_t3": {"qty": 1}}}},
        }
        items_p.write_text(json.dumps(items_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=x, y=y)

    na = data.get("next_action")
    assert isinstance(na, dict)
    assert na.get("schema") == "tile_next_action_v1"
    assert bool(na.get("can_start")) is True
    cta = na.get("cta")
    assert isinstance(cta, dict)
    assert cta.get("command_type") == "DUNGEON_ENTER"
    pb64 = cta.get("payload_b64")
    assert isinstance(pb64, str) and pb64
