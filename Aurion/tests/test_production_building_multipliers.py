import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def test_production_building_multipliers(tmp_path):
    """Wood production must be affected by lumberyard (not a single farm for all)."""

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Two villages on different coords (occupancy constraint), but we force the
    # same tile snapshot to isolate the building multiplier.
    villages_p = wd / "villages.json"
    villages = json.loads(villages_p.read_text(encoding="utf-8"))
    vmap = villages.get("villages") or {}

    v1 = {
        "name": "V1",
        "owner_id": "tg_1",
        "x": 0,
        "y": 0,
        "tile_resources": {"wood": 9, "clay": 5, "iron": 5, "food": 5},
        "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
        "buildings": {"hq": 1, "farm": 0, "barracks": 0, "scout_hut": 0, "lumberyard": 0, "clay_pit": 0, "iron_mine": 0, "crop_field": 0},
        "troops": {"militia": 0},
        "build_queue": [],
        "train_queue": [],
    }
    v2 = {
        "name": "V2",
        "owner_id": "tg_2",
        "x": 1,
        "y": 0,
        "tile_resources": {"wood": 9, "clay": 5, "iron": 5, "food": 5},
        "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
        "buildings": {"hq": 1, "farm": 0, "barracks": 0, "scout_hut": 0, "lumberyard": 2, "clay_pit": 0, "iron_mine": 0, "crop_field": 0},
        "troops": {"militia": 0},
        "build_queue": [],
        "train_queue": [],
    }

    vmap["v_001"] = v1
    vmap["v_002"] = v2
    villages["villages"] = vmap
    villages_p.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")

    players_p = wd / "players.json"
    players = json.loads(players_p.read_text(encoding="utf-8"))
    players["players"] = {
        "tg_1": {"nickname": "P1", "created_at_tick": 0, "village_id": "v_001", "status": "ACTIVE"},
        "tg_2": {"nickname": "P2", "created_at_tick": 0, "village_id": "v_002", "status": "ACTIVE"},
    }
    players_p.write_text(json.dumps(players, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")

    # One tick of production.
    run_tick(str(wd), contract_path=contract)

    villages2 = json.loads(villages_p.read_text(encoding="utf-8"))
    vmap2 = villages2.get("villages") or {}
    w1 = int(vmap2["v_001"].get("resources", {}).get("wood", 0))
    w2 = int(vmap2["v_002"].get("resources", {}).get("wood", 0))
    assert w2 > w1
