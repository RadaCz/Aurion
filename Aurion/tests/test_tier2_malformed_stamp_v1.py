"""D1.3.1: malformed migration stamp fail-closed on read; reject on write."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir
from game.mvp.ui_map_pois_v1 import write_map_pois
from game.world.map_content_migration_v1 import apply_tier2_bridge_migration
from game.world.map_poi_resolver_v1 import PoiResolverContext, tier2_anchors_for_seed

def _stamp_with_bad_anchors(world: dict, anchors) -> None:
    world.setdefault("map_content_migrations_v1", {})["tier2_bridge"] = {
        "version": 2,
        "seed": 1,
        "tier3_anchor": {"x": -14, "y": -21, "template_key": "cave_01", "tier": 3},
        "tier2_anchors": anchors,
    }


def test_projection_survives_malformed_v2_stamp(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    bandit = next(
        a for a in world["map_content_migrations_v1"]["tier2_bridge"]["tier2_anchors"]
        if a["template_key"] == "bandit_camp_01"
    )
    _stamp_with_bad_anchors(world, [
        {"x": int(bandit["x"]), "y": int(bandit["y"]), "template_key": "bandit_camp_01", "tier": 2},
        {"x": int(bandit["x"]), "y": int(bandit["y"]), "template_key": "shrine_01", "tier": 2},
    ])
    (tmp_path / "world.json").write_text(canonical_dumps(world) + "\n", encoding="utf-8")

    ctx = PoiResolverContext.from_workdir(str(tmp_path))
    assert ctx.stamp_degraded is True
    assert ctx.tier2_anchors != tier2_anchors_for_seed(1)
    write_map_pois(str(tmp_path), world_seed=1, map_radius=5, world=world)


def test_write_rejects_invalid_stamp_shape() -> None:
    from game.world.map_content_migration_v1 import validate_migration_stamp

    ok, reason = validate_migration_stamp(
        {
            "version": 2,
            "seed": 1,
            "tier3_anchor": {"x": 0, "y": 0, "template_key": "cave_01", "tier": 3},
            "tier2_anchors": [
                {"x": 1, "y": 2, "template_key": "bandit_camp_01", "tier": 2},
                {"x": 3, "y": 4, "template_key": "bandit_camp_01", "tier": 2},
            ],
        }
    )
    assert ok is False
    assert reason == "invalid_tier2_anchors"
