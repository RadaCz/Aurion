import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _count_unknown(map_obj: dict) -> int:
    tiles = map_obj.get("tiles") or []
    n = 0
    for row in tiles:
        for t in row:
            if isinstance(t, dict) and t.get("unknown") is True:
                n += 1
    return n


def test_fog_of_war_unknown_then_scan_reveals(tmp_path):
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={
                "player_id": "alice",
                "type": "REGISTER",
                "payload": {"nickname": "Alice", "village_name": "A", "x": 0, "y": 0},
                "client_request_id": "reg1",
            },
        )
        assert st == 200
        assert obj.get("status") == "ok"

    run_tick(str(wd), contract_path=contract)

    # determine actual village coords (REGISTER may relocate if occupied)
    vdoc = json.loads((wd / "villages.json").read_text("utf-8"))
    cx, cy = 0, 0
    for _, vv in (vdoc.get("villages") or {}).items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == "alice":
            cx, cy = int(vv.get("x") or 0), int(vv.get("y") or 0)
            break

    # REGISTER now reveals a square radius-10 neighborhood; request a wider window
    # so far tiles remain fogged until SCAN_AREA expands seen/scanned sets.
    map_radius = 12
    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st, wm, _hdrs = http_json("127.0.0.1", port2, "GET", f"/api/game/world_map?player_id=alice&radius={map_radius}")
        assert st == 200
        n0 = _count_unknown(wm)
        assert n0 > 0

        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port2,
            "POST",
            "/api/game/command",
            body={
                "player_id": "alice",
                "type": "SCAN_AREA",
                "payload": {"x": cx + 10, "y": cy, "radius": 10},
                "client_request_id": "scan1",
            },
        )
        assert st == 200
        assert obj.get("status") == "ok"

    run_tick(str(wd), contract_path=contract)

    pdoc = json.loads((wd / "players.json").read_text("utf-8"))
    alice = (pdoc.get("players") or {}).get("alice") or {}
    assert isinstance(alice.get("scanned_tiles"), list) and len(alice["scanned_tiles"]) > 0

    with start_game_api_server(workdir=str(wd)) as (_httpd3, port3):
        st, wm2, _hdrs = http_json("127.0.0.1", port3, "GET", f"/api/game/world_map?player_id=alice&radius={map_radius}")
        assert st == 200
        n1 = _count_unknown(wm2)
        assert n1 < n0
