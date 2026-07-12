"""Variant A (owner-approved 2026-07-12): floor production after the full chain.

Found by the tempo analysis: per-tick production floored base*multiplier
BEFORE applying the tick rate — floor(3 * 1.15 * 0.25) = 0, then * rate 5
stays 0. Any tile with base <= 3 became a dead resource once villager
allocation (default 25%) entered the multiplier: a Lumberyard L1 on a
wood-3 tile visibly "did nothing" (resource bar +0 forever).

The fix applies the tick rate before the single final floor:
floor(3 * 5 * 1.15 * 0.25) = floor(4.3125) = 4 per tick. Whole-number
products are unchanged (floor(b*m) * r == floor(b*m*r) when b*m is whole),
so worlds without villager allocation keep their exact numbers.
"""

from __future__ import annotations

import pytest

from game.mvp.production_engine import (
    compute_production,
    compute_village_production_snapshot,
)

pytestmark = [pytest.mark.product]


def _village(tile_resources, buildings=None, villagers=None):
    v = {
        "id": "v_test",
        "x": 0,
        "y": 0,
        "tile_resources": dict(tile_resources),
        "buildings": dict(buildings or {}),
        "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
    }
    if villagers is not None:
        v["villagers"] = villagers
    return v


def _compute(village, *, faction_bonuses=None, rate=5):
    return compute_production(
        village,
        {},
        {"production_multiplier": 1.0},
        get_tile=lambda x, y: {},
        world_seed=1,
        tick_rate=rate,
        storage_bonus=0.0,
        region_bonus_per_owned_tile=0,
        max_region_bonus=0,
        owned_tiles=0,
        faction_bonuses=faction_bonuses,
    )


def test_low_base_tile_is_not_floored_to_zero():
    """base 3 * lumberyard L1 (1.15) * alloc 0.25 * rate 5 -> 4, not 0."""
    v = _village({"wood": 3, "clay": 0, "iron": 0, "food": 0},
                 buildings={"lumberyard": 1})
    snap = _compute(v, faction_bonuses={"wood": 0.25}, rate=5)
    assert snap["per_tick"]["wood"] == 4, (
        "flooring before the tick rate erases low-base tiles: "
        f"got {snap['per_tick']['wood']}, expected floor(3*1.15*0.25*5)=4"
    )


def test_whole_number_products_are_unchanged():
    """No allocation in play: base 5 * mult 1.0 * rate 5 stays exactly 25."""
    v = _village({"wood": 0, "clay": 0, "iron": 0, "food": 5})
    snap = _compute(v, faction_bonuses=None, rate=5)
    assert snap["per_tick"]["food"] == 25


def test_snapshot_end_to_end_with_villagers_enabled():
    """Full SSOT path: villagers 25% allocation on a wood-3 tile produces 4."""
    v = _village(
        {"wood": 3, "clay": 0, "iron": 0, "food": 0},
        buildings={"lumberyard": 1},
        villagers={"total": 10,
                   "alloc_milli": {"wood": 250, "clay": 250, "iron": 250, "food": 250}},
    )
    snap = compute_village_production_snapshot(
        v,
        {},
        world={"seed": 1, "production_multiplier": 1.0,
               "params": {"resource_rate_per_tick": 5}},
        world_config={"villagers": {"enabled": True}},
        get_tile=lambda x, y: {},
        factions_doc={},
        ruleset_params={"resource_rate_per_tick": 5},
        storage_bonus=0.0,
    )
    assert snap["per_tick"]["wood"] == 4, (
        f"got {snap['per_tick']['wood']}; a Lumberyard L1 on a wood-3 tile "
        "must visibly produce once the rate is applied before the floor"
    )
