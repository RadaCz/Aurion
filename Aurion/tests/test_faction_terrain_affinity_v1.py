"""Territory x Faction depth interlock: owned tiles of your faction's terrain boost
that faction's resource. Sylvan + owned FOREST tiles -> bonus wood/tick."""

from __future__ import annotations

import json
from pathlib import Path

from game.world.map_generator import get_tile
from game.mvp.tick_runner import init_workdir, run_tick


def _write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _find_forest_tiles(seed: str, n: int) -> list[str]:
    out: list[str] = []
    for x in range(-15, 16):
        for y in range(-15, 16):
            if str((get_tile(x, y, seed) or {}).get("terrain_type") or "") == "forest":
                out.append(f"{x},{y}")
                if len(out) >= n:
                    return out
    return out


def _village(owner: str, x: int, y: int) -> dict:
    return {
        "name": owner + "_v",
        "owner_id": owner,
        "x": x,
        "y": y,
        "tile_resources": {"wood": 20, "clay": 0, "iron": 0, "food": 0},
        "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
        "buildings": {"hq": 1, "barracks": 0, "farm": 0, "lumberyard": 0, "clay_pit": 0, "iron_mine": 0, "crop_field": 0},
        "troops": {"militia": 0, "archer": 0},
        "build_queue": [],
        "train_queue": [],
    }


def test_faction_terrain_affinity_boosts_matching_resource(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    forest = _find_forest_tiles("1", 3)
    assert len(forest) == 3, "need 3 deterministic forest tiles for seed 1"

    # Two identical Sylvan players; p1 owns 3 forest tiles, p2 owns none.
    players = {
        "schema": "players_v0",
        "players": {
            "p1": {"name": "p1", "created_tick": 0, "faction_id": "sylvan", "village_id": "v1"},
            "p2": {"name": "p2", "created_tick": 0, "faction_id": "sylvan", "village_id": "v2"},
        },
    }
    villages = {"schema": "villages_v0", "villages": {"v1": _village("p1", 0, 0), "v2": _village("p2", 1, 0)}}
    _write_json(wd / "players.json", players)
    _write_json(wd / "villages.json", villages)
    _write_json(wd / "tiles.json", {"schema": "tiles_v0", "schema_version": 1, "owners": {k: "p1" for k in forest}})

    run_tick(str(wd), contract_path=str(contract))

    vd = json.loads((wd / "villages.json").read_text("utf-8"))
    w1 = int(vd["villages"]["v1"]["resources"].get("wood") or 0)
    w2 = int(vd["villages"]["v2"]["resources"].get("wood") or 0)

    # p1 owns 3 forest tiles -> +2/tick each = +6 wood over p2 (same base, same faction).
    assert w1 - w2 == 6, (w1, w2)
