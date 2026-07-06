"""Dungeon raid must require either troops or equipped villagers (militia_gear).

Deterministic invariant:
- If payload.troops is empty and village.militia_gear has no units, DUNGEON_RAID is rejected with error "no_troops".
"""

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_dungeon_raid_requires_squad(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=123, season_length_ticks=100)
    (wd / "contract.json").write_text(json.dumps({"schema": "contract_v0"}, indent=2), encoding="utf-8")

    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
        client_request_id="reg1",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Find p1 village
    villages = _read_json(wd / "villages.json")
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    vid = None
    for k, v in vmap.items():
        if isinstance(v, dict) and str(v.get("owner_id") or "") == "p1":
            vid = str(k)
            break
    assert vid is not None

    # Zero out troops and militia_gear
    v = vmap[vid]
    v["troops"] = {"militia": 0, "archer": 0, "scout": 0}
    v["militia_gear"] = {}
    vmap[vid] = v
    villages["villages"] = vmap
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Find a deterministic dungeon POI near origin
    world_seed = "123"
    dx = dy = None
    for x in range(-10, 11):
        for y in range(-10, 11):
            t = get_tile(x, y, world_seed)
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
                dx, dy = x, y
                break
        if dx is not None:
            break
    assert dx is not None and dy is not None

    write_command(
        str(wd),
        player_id="p1",
        command_type="DUNGEON_RAID",
        payload={"x": int(dx), "y": int(dy), "troops": {}, "choice": "hold", "from_village_id": vid},
        client_request_id="raid1",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    players = _read_json(wd / "players.json")
    pdoc = (players.get("players") or {}).get("p1")
    assert isinstance(pdoc, dict)
    pr = pdoc.get("processed_requests")
    assert isinstance(pr, list) and pr
    last = pr[-1]
    assert isinstance(last, dict)
    res = last.get("result")
    assert isinstance(res, dict)
    assert res.get("applied") is False
    assert str(res.get("error") or "") == "no_troops"
