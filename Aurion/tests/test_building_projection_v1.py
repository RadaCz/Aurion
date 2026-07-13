"""Building projection layer — runtime-truthful 'next upgrade + why' for every
upgradeable building in a village. Wraps action_preview_v1.preview_build()."""

from __future__ import annotations

import pytest

from game.mvp.building_projection_v1 import (
    PROJECTABLE_BUILDINGS,
    compute_building_projections,
)

pytestmark = [pytest.mark.product]


def _village(**buildings: int) -> dict:
    return {
        "buildings": dict(buildings),
        "resources": {"wood": 999, "clay": 999, "iron": 999, "food": 999},
        "tile_resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10},
    }


def test_projections_cover_all_projectable_buildings():
    v = _village(hq=1, warehouse=1, granary=1, barracks=0,
                 wall=0, market=0, workshop=0, forge=0,
                 lumberyard=1, clay_pit=1, iron_mine=1, crop_field=1)
    proj = compute_building_projections(v)
    for bid in PROJECTABLE_BUILDINGS:
        assert bid in proj, f"missing projection for {bid}"
        entry = proj[bid]
        assert "current_level" in entry
        assert "next_level" in entry
        assert entry["next_level"] == entry["current_level"] + 1
        assert isinstance(entry["cost"], dict)
        assert entry["duration_ticks"] > 0


def test_resource_field_projection_has_production_delta():
    v = _village(lumberyard=1)
    params = {"resource_rate_per_tick": 5}
    proj = compute_building_projections(v, ruleset_params=params)
    entry = proj["lumberyard"]
    assert entry["current_level"] == 1
    assert entry["next_level"] == 2
    eff = entry["effect"]
    assert "production_delta" in eff
    assert eff["production_delta"]["wood"] > 0
    assert entry["hint_key"] == "preview.hint.production_delta"


def test_warehouse_projection_has_capacity_delta():
    v = _village(warehouse=1)
    proj = compute_building_projections(v)
    entry = proj["warehouse"]
    eff = entry["effect"]
    assert "capacity_delta" in eff
    assert eff["capacity_delta"]["storage"] > 0
    assert entry["hint_key"] == "preview.hint.capacity_delta"


def test_barracks_projection_has_unlock_hint():
    v = _village(barracks=0)
    proj = compute_building_projections(v)
    entry = proj["barracks"]
    assert entry["effect"].get("unlock") == "militia_training"
    assert entry["hint_key"] == "preview.hint.unlock_militia"


def test_empty_village_returns_level_zero_projections():
    proj = compute_building_projections({})
    for bid in PROJECTABLE_BUILDINGS:
        assert proj[bid]["current_level"] == 0
        assert proj[bid]["next_level"] == 1


def test_projection_cost_matches_economy_costs():
    from game.mvp.economy_costs import build_cost

    v = _village(hq=2)
    proj = compute_building_projections(v)
    entry = proj["hq"]
    assert entry["cost"] == dict(build_cost("hq", 3))


def test_projection_deterministic():
    v = _village(lumberyard=2, warehouse=1, hq=1)
    params = {"resource_rate_per_tick": 5}
    a = compute_building_projections(v, ruleset_params=params)
    b = compute_building_projections(v, ruleset_params=params)
    assert a == b
