"""status_cli farm_level must count crop_field alias."""

from __future__ import annotations

from game.mvp.status_cli import _calculate_building_effects


def test_farm_level_counts_crop_field():
    effects = _calculate_building_effects(
        v={"buildings": {"farm": 0, "crop_field": 2}, "tile_resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10}},
        params={"resource_rate_per_tick": 5},
        world_seed=1,
    )
    assert int(effects.get("farm_level") or 0) == 2
