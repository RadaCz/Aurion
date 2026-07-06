"""D1.3.1: POI resolver loads world.json at most once per map projection."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir
from game.mvp.ui_map_pois_v1 import write_map_pois
from game.world.map_content_migration_v1 import apply_tier2_bridge_migration
from game.world.map_generator import get_tile
from game.world.map_poi_resolver_v1 import PoiResolverContext


@pytest.fixture()
def migrated_world(tmp_path: Path) -> Path:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    return tmp_path


def test_map_projection_21x21_reads_world_json_once(migrated_world: Path) -> None:
    reads = {"n": 0}
    real_read_text = Path.read_text
    wp = migrated_world / "world.json"

    def _counting_read_text(self: Path, *args, **kwargs):
        if self == wp:
            reads["n"] += 1
        return real_read_text(self, *args, **kwargs)

    with patch.object(Path, "read_text", _counting_read_text):
        write_map_pois(str(migrated_world), world_seed=1, map_radius=21)

    assert reads["n"] == 1


def test_all_tiles_share_same_immutable_poi_context(migrated_world: Path) -> None:
    world = json.loads((migrated_world / "world.json").read_text(encoding="utf-8"))
    ctx = PoiResolverContext.from_world(world)
    ctx2 = PoiResolverContext.from_world(world)
    assert ctx.tier2_anchors == ctx2.tier2_anchors
    assert ctx is not ctx2

    tiles_a = []
    tiles_b = []
    for y in range(-21, 22):
        for x in range(-21, 22):
            tiles_a.append(canonical_dumps(get_tile(x, y, "1", poi_context=ctx)))
            tiles_b.append(canonical_dumps(get_tile(x, y, "1", poi_context=ctx2)))
    assert tiles_a == tiles_b
