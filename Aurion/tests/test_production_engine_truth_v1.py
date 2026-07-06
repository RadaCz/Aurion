from __future__ import annotations

import copy
import json

import pytest


def _tile(wood: int, clay: int, iron: int, food: int) -> dict:
    return {"resources": {"wood": wood, "clay": clay, "iron": iron, "food": food}}


def test_production_engine_deterministic_v1() -> None:
    from game.mvp.production_engine import compute_production

    village = {"x": 0, "y": 0, "buildings": {"lumberyard": 1}, "research_done": [], "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}}
    player = {"hero": {"perks": {"production": 0}}, "faction": None}

    snap1 = compute_production(
        village,
        player,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 10, 10, 10),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
        faction_bonuses=None,
    )
    snap2 = compute_production(
        village,
        player,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 10, 10, 10),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
        faction_bonuses=None,
    )
    assert json.dumps(snap1, sort_keys=True) == json.dumps(snap2, sort_keys=True)


def test_production_engine_building_effect_v1() -> None:
    from game.mvp.production_engine import compute_production

    base_v = {"x": 0, "y": 0, "buildings": {}, "research_done": [], "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}}
    player = {"hero": {"perks": {"production": 0}}, "faction": None}
    s1 = compute_production(
        {**base_v, "buildings": {"lumberyard": 1}},
        player,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 0, 0, 0),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
    )
    s2 = compute_production(
        {**base_v, "buildings": {"lumberyard": 2}},
        player,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 0, 0, 0),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
    )
    assert int(s2["per_tick"]["wood"]) > int(s1["per_tick"]["wood"])


def test_production_engine_research_effect_v1() -> None:
    from game.mvp.production_engine import compute_production

    village = {"x": 0, "y": 0, "buildings": {"lumberyard": 1}, "research_done": [], "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}}
    player = {"hero": {"perks": {"production": 0}}, "faction": None}

    s0 = compute_production(
        village,
        player,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 10, 10, 0),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
    )
    v1 = copy.deepcopy(village)
    v1["research_done"] = ["industry_1"]
    s1 = compute_production(
        v1,
        player,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 10, 10, 0),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
    )
    assert int(s1["per_tick"]["wood"]) > int(s0["per_tick"]["wood"])


def test_production_engine_perk_effect_v1() -> None:
    from game.mvp.production_engine import compute_production

    village = {"x": 0, "y": 0, "buildings": {}, "research_done": [], "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}}
    p0 = {"hero": {"perks": {"production": 0}}, "faction": None}
    p1 = {"hero": {"perks": {"production": 5}}, "faction": None}
    s0 = compute_production(
        village,
        p0,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 10, 10, 10),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
    )
    s1 = compute_production(
        village,
        p1,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 10, 10, 10),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
    )
    assert int(s1["per_tick"]["wood"]) > int(s0["per_tick"]["wood"])


def test_production_engine_world_modifier_flooring_v1() -> None:
    from game.mvp.production_engine import compute_production

    village = {"x": 0, "y": 0, "buildings": {}, "research_done": [], "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}}
    player = {"hero": {"perks": {"production": 0}}, "faction": None}
    s = compute_production(
        village,
        player,
        {"production_multiplier": 1.5},
        get_tile=lambda x, y: _tile(3, 0, 0, 0),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
    )
    # floor(3*1.5) == 4
    assert int(s["per_tick"]["wood"]) == 4


def test_production_engine_no_side_effects_v1() -> None:
    from game.mvp.production_engine import compute_production

    village = {"x": 0, "y": 0, "buildings": {"warehouse": 1}, "research_done": [], "resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10}}
    player = {"hero": {"perks": {"production": 0}}, "faction": None}
    before = copy.deepcopy(village)
    _ = compute_production(
        village,
        player,
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: _tile(10, 10, 10, 10),
        world_seed=1,
        tick_rate=1,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
    )
    assert village == before


def test_production_engine_cap_enforced_v1() -> None:
    from game.mvp.production_engine import apply_production

    v = {"resources": {"wood": 9999, "clay": 0, "iron": 0, "food": 0}}
    snap = {"per_tick": {"wood": 10, "clay": 0, "iron": 0, "food": 0}, "caps": {"wood": 100, "clay": 100, "iron": 100, "food": 100}}
    apply_production(v, snap, 1)
    assert int(v["resources"]["wood"]) == 100


def test_production_engine_invariant_breaker_negative_base_v1() -> None:
    from game.mvp.production_engine import ProductionContractError, compute_production

    village = {"x": 0, "y": 0, "buildings": {}, "research_done": [], "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}}
    player = {"hero": {"perks": {"production": 0}}, "faction": None}
    with pytest.raises(ProductionContractError):
        _ = compute_production(
            village,
            player,
            {"production_multiplier": 1.0},
            get_tile=lambda x, y: _tile(-1, 0, 0, 0),
            world_seed=1,
            tick_rate=1,
            storage_bonus=0.0,
            region_bonus_per_owned_tile=0,
            max_region_bonus=0,
            owned_tiles=0,
        )
