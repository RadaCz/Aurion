"""v699 — action preview parity with tick_runner SSOT."""

from __future__ import annotations

from copy import deepcopy

from game.mvp.action_preview_v1 import preview_build, preview_train
from game.mvp.economy_costs import build_cost
from game.mvp.production_engine import compute_production, compute_village_production_snapshot
from game.mvp.unit_economy import unit_train_cost, unit_train_duration
from game.mvp.player_flow_actions_v1 import enrich_action_economy


def _village(**buildings: int) -> dict:
    return {
        "buildings": dict(buildings),
        "resources": {"wood": 999, "clay": 999, "iron": 999, "food": 999},
        "tile_resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10},
    }


def test_preview_train_cost_matches_unit_economy():
    for unit in ("militia", "archer", "scout"):
        for n in (1, 3):
            prev = preview_train(_village(), unit=unit, amount=n)
            assert prev["cost"] == unit_train_cost(unit, amount=n)
            assert prev["duration_ticks"] == unit_train_duration(unit, amount=n)


def test_preview_build_farm_cost_matches_economy_costs():
    v = _village(farm=0)
    prev = preview_build(v, {}, {}, building="farm", target_level=1)
    assert prev["cost"] == build_cost("farm", 1)


def test_preview_build_farm_production_delta_from_engine():
    v = _village(farm=0, crop_field=0)
    params = {"resource_rate_per_tick": 5}
    gt = lambda _x, _y: {}
    before = compute_village_production_snapshot(v, {}, world={"seed": 1, "params": params}, get_tile=gt, ruleset_params=params)
    after_v = deepcopy(v)
    after_v["buildings"]["farm"] = 1
    after_v["buildings"]["crop_field"] = 1
    after = compute_village_production_snapshot(after_v, {}, world={"seed": 1, "params": params}, get_tile=gt, ruleset_params=params)
    prev = preview_build(v, {}, {}, building="farm", target_level=1, ruleset_params=params)
    delta = int(prev["effect"]["production_delta"]["food"])
    expected = int(after["per_tick"]["food"]) - int(before["per_tick"]["food"])
    assert delta == expected
    assert delta > 0


def test_production_snapshot_faction_bonus():
    v = _village(crop_field=1)
    params = {"resource_rate_per_tick": 3}
    gt = lambda _x, _y: {}
    base = compute_village_production_snapshot(v, {"faction_id": "none"}, world={"seed": 1, "params": params}, get_tile=gt, ruleset_params=params)
    boosted = compute_village_production_snapshot(
        v,
        {"faction_id": "ferrogoth"},
        world={"seed": 1, "params": params},
        get_tile=gt,
        ruleset_params=params,
        factions_doc={
            "factions": {
                "ferrogoth": {"production_bonus_milli": {"wood": 100, "clay": 100, "iron": 100, "food": 100}},
            }
        },
    )
    assert int(boosted["per_tick"]["food"]) >= int(base["per_tick"]["food"])


def test_production_snapshot_villager_allocation():
    v = _village(lumberyard=1)
    v["villagers"] = {"total": 20, "alloc_milli": {"wood": 700, "clay": 100, "iron": 100, "food": 100}}
    params = {"resource_rate_per_tick": 2}
    wc = {"villagers": {"enabled": True}}
    gt = lambda _x, _y: {}
    wood_heavy = compute_village_production_snapshot(
        v, {}, world={"seed": 1, "params": params}, world_config=wc, get_tile=gt, ruleset_params=params,
    )
    v2 = deepcopy(v)
    v2["villagers"]["alloc_milli"] = {"wood": 100, "clay": 100, "iron": 100, "food": 700}
    food_heavy = compute_village_production_snapshot(
        v2, {}, world={"seed": 1, "params": params}, world_config=wc, get_tile=gt, ruleset_params=params,
    )
    assert int(wood_heavy["per_tick"]["wood"]) > int(food_heavy["per_tick"]["wood"])


def test_production_snapshot_research_and_storage():
    v = _village(crop_field=1, warehouse=1)
    v["research_done"] = ["farming_1"]
    v["storage_bonus"] = 0.1
    params = {"resource_rate_per_tick": 4}
    gt = lambda _x, _y: {}
    snap = compute_village_production_snapshot(
        v, {}, world={"seed": 1, "params": params}, get_tile=gt, ruleset_params=params, storage_bonus=0.1,
    )
    plain = compute_village_production_snapshot(
        {**v, "research_done": [], "storage_bonus": 0.0},
        {},
        world={"seed": 1, "params": params},
        get_tile=gt,
        ruleset_params=params,
        storage_bonus=0.0,
    )
    assert int(snap["per_tick"]["food"]) >= int(plain["per_tick"]["food"])
    assert int(snap["caps"]["wood"]) >= int(plain["caps"]["wood"])


def test_enrich_never_disables_when_resources_sufficient():
    action = {
        "id": "train_militia_2",
        "api": "/api/game/quick/train",
        "query": {"unit": "militia", "n": 2},
        "enabled": True,
    }
    out = enrich_action_economy(
        action,
        buildings={"barracks": 1},
        resources={"wood": 999, "clay": 999, "iron": 999, "food": 999},
        village=_village(barracks=1),
    )
    assert out.get("enabled") is not False
    assert out.get("cost") == unit_train_cost("militia", amount=2)
