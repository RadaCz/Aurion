import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_production_uses_tile_resources(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")
    seed = "1"

    # pick two nearby tiles with different wood base
    a = (0, 0)
    b = None
    a_wood = int((get_tile(a[0], a[1], seed).get("resources") or {}).get("wood", 0))
    for x in range(-3, 4):
        for y in range(-3, 4):
            w = int((get_tile(x, y, seed).get("resources") or {}).get("wood", 0))
            if w != a_wood:
                b = (x, y)
                b_wood = w
                break
        if b is not None:
            break
    assert b is not None

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, _, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/register",
            body={
                "player_id": "tg_1",
                "nickname": "P1",
                "village_name": "V1",
                "x": a[0],
                "y": a[1],
                "client_request_id": "tgmsg_1_1",
            },
        )
        assert st == 202
        st, _, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/register",
            body={
                "player_id": "tg_2",
                "nickname": "P2",
                "village_name": "V2",
                "x": b[0],
                "y": b[1],
                "client_request_id": "tgmsg_2_1",
            },
        )
        assert st == 202

    # one tick of production
    run_tick(str(wd), contract_path=contract)

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") or {}
    # locate villages for tg_1 and tg_2
    v1 = next(v for v in vmap.values() if v.get("owner_id") == "tg_1")
    v2 = next(v for v in vmap.values() if v.get("owner_id") == "tg_2")
    w1 = int(v1.get("resources", {}).get("wood", 0))
    w2 = int(v2.get("resources", {}).get("wood", 0))

    # Higher wood base should produce >= wood
    if b_wood > a_wood:
        assert w2 >= w1
    else:
        assert w1 >= w2
