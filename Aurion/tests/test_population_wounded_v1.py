"""Population tension: wounded villagers (from battle losses) cut per-tick production
until they heal — so combat losses hurt your economy (raiding <-> economy interlock)."""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def _write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _village(owner: str, x: int, y: int) -> dict:
    return {
        "name": owner + "_v",
        "owner_id": owner,
        "x": x,
        "y": y,
        "tile_resources": {"wood": 20, "clay": 20, "iron": 20, "food": 20},
        "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
        "buildings": {"hq": 1, "barracks": 0, "farm": 0, "lumberyard": 0, "clay_pit": 0, "iron_mine": 0, "crop_field": 0},
        "troops": {"militia": 0, "archer": 0},
        "build_queue": [],
        "train_queue": [],
    }


def test_wounded_villagers_cut_production(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Same faction so production bonuses are identical; difference is only wounded.
    players = {
        "schema": "players_v0",
        "players": {
            "p1": {"name": "p1", "created_tick": 0, "faction_id": "humans", "village_id": "v1"},
            "p2": {"name": "p2", "created_tick": 0, "faction_id": "humans", "village_id": "v2"},
        },
    }
    villages = {"schema": "villages_v0", "villages": {"v1": _village("p1", 0, 0), "v2": _village("p2", 1, 0)}}
    _write_json(wd / "players.json", players)
    _write_json(wd / "villages.json", villages)
    # p1's workforce has 4 wounded; p2 has none.
    _write_json(wd / "villager_pools.json", {
        "schema": "villager_pool_v1",
        "pools": {"v1": {"total": 10, "alive": 6, "wounded": 4, "last_regen_tick": 0}},
    })

    run_tick(str(wd), contract_path=str(contract))

    vd = json.loads((wd / "villages.json").read_text("utf-8"))
    r1 = vd["villages"]["v1"]["resources"]
    r2 = vd["villages"]["v2"]["resources"]

    # 4 wounded -> -4/tick on every resource for p1 vs the identical-but-healthy p2.
    for k in ("wood", "clay", "iron", "food"):
        assert int(r2.get(k, 0)) - int(r1.get(k, 0)) == 4, (k, r1, r2)
