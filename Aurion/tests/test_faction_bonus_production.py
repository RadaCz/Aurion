import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def _write_json(p: Path, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_faction_bonus_applies_to_production(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Two villages with identical tile resources and buildings.
    players = {
        "schema": "players_v0",
        "players": {
            "p1": {"name": "p1", "created_tick": 0, "faction_id": "sylvan", "village_id": "v1"},
            "p2": {"name": "p2", "created_tick": 0, "faction_id": "ferrogoth", "village_id": "v2"},
        },
    }
    villages = {
        "schema": "villages_v0",
        "villages": {
            "v1": {
                "name": "v1",
                "owner_id": "p1",
                "x": 0,
                "y": 0,
                "tile_resources": {"wood": 20, "clay": 0, "iron": 0, "food": 0},
                "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
                "buildings": {"hq": 1, "barracks": 0, "farm": 0, "lumberyard": 0, "clay_pit": 0, "iron_mine": 0, "crop_field": 0},
                "troops": {"militia": 0, "archer": 0},
                "build_queue": [],
                "train_queue": [],
            },
            "v2": {
                "name": "v2",
                "owner_id": "p2",
                "x": 1,
                "y": 0,
                "tile_resources": {"wood": 20, "clay": 0, "iron": 0, "food": 0},
                "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
                "buildings": {"hq": 1, "barracks": 0, "farm": 0, "lumberyard": 0, "clay_pit": 0, "iron_mine": 0, "crop_field": 0},
                "troops": {"militia": 0, "archer": 0},
                "build_queue": [],
                "train_queue": [],
            },
        },
    }
    _write_json(wd / "players.json", players)
    _write_json(wd / "villages.json", villages)

    # Run one tick of production.
    run_tick(str(wd), contract_path=str(contract))

    vd = _load_json(wd / "villages.json")
    w1 = int(vd["villages"]["v1"]["resources"].get("wood") or 0)
    w2 = int(vd["villages"]["v2"]["resources"].get("wood") or 0)

    world = _load_json(wd / "world.json")
    params = (world.get("params") or {}) if isinstance(world, dict) else {}
    try:
        rate = int(params.get("resource_rate_per_tick") or 1)
    except (ValueError, TypeError):
        rate = 1
    base = 20 * int(rate)
    # Faction Doctrines v1: Sylvan has +15% wood (engine caps faction bonus at +150
    # milli); Ferrogoth has no wood bonus.
    assert w2 == base
    assert w1 == (base * 1150) // 1000
