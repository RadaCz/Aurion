import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _last_command_result(wd: Path) -> dict:
    audit = json.loads((wd / "audit.json").read_text("utf-8"))
    applied = audit.get("commands_applied") or []
    assert isinstance(applied, list) and applied
    last = applied[-1]
    assert isinstance(last, dict)
    r = last.get("result")
    assert isinstance(r, dict)
    return r


def _set_player_xy(wd: Path, pid: str, x: int, y: int) -> None:
    p = wd / "players.json"
    doc = json.loads(p.read_text("utf-8"))
    players = doc.get("players") if isinstance(doc, dict) else None
    assert isinstance(players, dict)
    pl = players.get(pid)
    assert isinstance(pl, dict)
    pl["x"] = int(x)
    pl["y"] = int(y)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n", "utf-8")


def test_tier3_dungeon_requires_key(tmp_path):
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
                "127.0.0.1", port, "POST", "/api/game/command",
                body={"player_id":"alice","type":"REGISTER","payload":{"nickname":"Alice","village_name":"A","x":0,"y":0},"client_request_id":"reg1"},
            )
        assert st == 200 and obj.get("status") == "ok"
    run_tick(str(wd), contract_path=contract)

    # create hero
    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st, obj, _hdrs = http_json(
                "127.0.0.1", port2, "POST", "/api/game/command",
                body={"player_id":"alice","type":"HERO_CREATE","payload":{},"client_request_id":"hero1"},
            )
        assert st == 200 and obj.get("status") == "ok"
    run_tick(str(wd), contract_path=contract)

    heroes = json.loads((wd/"heroes.json").read_text("utf-8"))
    hero_id = None
    for it in heroes.get("items") or []:
        if isinstance(it, dict) and str(it.get("owner_id") or "") == "alice":
            hero_id = str(it.get("hero_id") or "")
            break
    assert hero_id

    villages = json.loads((wd/"villages.json").read_text("utf-8"))
    # pick the player village (ignore NPC villages)
    vid = None
    for k,vv in (villages.get("villages") or {}).items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == "alice":
            vid = str(k)
            break
    assert vid is not None
    v = villages["villages"][vid]
    v["troops"] = {"militia": 10, "archer": 5}
    v["troops_locked"] = {"militia": 0, "archer": 0}
    (wd/"villages.json").write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True, indent=2)+"\n","utf-8")

    world = json.loads((wd/"world.json").read_text("utf-8"))
    seed = str(world.get("seed") or 1)

    # find a cave_01 POI tile deterministically
    cave_xy = None
    for x in range(-30, 31):
        for y in range(-30, 31):
            t = get_tile(x, y, seed)
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and poi.get("type") == "dungeon" and poi.get("key") == "cave_01":
                cave_xy = (x, y)
                break
        if cave_xy:
            break
    assert cave_xy is not None

    # This test targets tier/key gating, not travel loop.
    # Ensure the player is physically on the target tile.
    _set_player_xy(wd, "alice", int(cave_xy[0]), int(cave_xy[1]))

    with start_game_api_server(workdir=str(wd)) as (_httpd3, port3):
        st, obj, _hdrs = http_json(
                "127.0.0.1", port3, "POST", "/api/game/command",
                body={"player_id":"alice","type":"DUNGEON_ENTER","payload":{"hero_id":hero_id,"village_id":vid,"x":cave_xy[0],"y":cave_xy[1],"squad":{"militia":1,"archer":0},"tactic":"raid"},"client_request_id":"den1"},
            )
        assert st == 200 and obj.get("status") == "ok"

    run_tick(str(wd), contract_path=contract)
    res = _last_command_result(wd)
    assert res.get("applied") is False
    # tier3 must require key
    assert res.get("error") in ("DUNGEON_KEY_REQUIRED", "DUNGEON_TIER_LOCKED")
    assert res.get("human_hint") is not None
