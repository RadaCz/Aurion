"""D1.3.1: malformed v2 stamp read safety + write-side repair with pinned run."""

from __future__ import annotations

import json
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir
from game.world.map_content_migration_v1 import apply_tier2_bridge_migration, validate_migration_stamp
from game.world.map_poi_anchors_v1 import tier2_anchors_for_seed
from game.world.map_poi_resolver_v1 import PoiResolverContext, stamp_is_degraded

REPO = Path(__file__).resolve().parents[1]


def _corrupt_v2_stamp(world: dict, *, bandit_xy: tuple[int, int]) -> None:
    bx, by = bandit_xy
    world["map_content_migrations_v1"] = {
        "tier2_bridge": {
            "version": 2,
            "seed": 1,
            "tier3_anchor": {"x": -14, "y": -21, "template_key": "cave_01", "tier": 3},
            "tier2_anchors": [
                {"x": bx, "y": by, "template_key": "bandit_camp_01", "tier": 2},
                {"x": bx, "y": by, "template_key": "shrine_01", "tier": 2},
            ],
        }
    }


def test_malformed_v2_read_does_not_switch_to_seed_defaults(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    corrupt_xy = (99, -7)
    assert corrupt_xy not in {a[:2] for a in tier2_anchors_for_seed(1)}

    _corrupt_v2_stamp(world, bandit_xy=corrupt_xy)
    (tmp_path / "world.json").write_text(canonical_dumps(world) + "\n", encoding="utf-8")

    ctx = PoiResolverContext.from_world(world)
    assert stamp_is_degraded(world)
    assert ctx.stamp_degraded is True
    assert ctx.tier2_anchors != tier2_anchors_for_seed(1)
    assert (corrupt_xy[0], corrupt_xy[1], "bandit_camp_01") in ctx.tier2_anchors
    assert len(ctx.tier2_anchors) == 1


def test_repair_restores_valid_stamp_and_pins_active_run(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    bandit = next(
        a for a in world["map_content_migrations_v1"]["tier2_bridge"]["tier2_anchors"]
        if a["template_key"] == "bandit_camp_01"
    )
    bx, by = int(bandit["x"]), int(bandit["y"])
    _corrupt_v2_stamp(world, bandit_xy=(bx, by))
    (tmp_path / "world.json").write_text(canonical_dumps(world) + "\n", encoding="utf-8")

    runs = {
        "schema": "dungeon_runs_v1",
        "runs": {
            "run1": {
                "run_id": "run1",
                "player_id": "p1",
                "x": bx,
                "y": by,
                "tier": 2,
                "room": 1,
                "status": "ACTIVE",
                "key_consumed": True,
            }
        },
    }
    (tmp_path / "dungeon_runs.json").write_text(canonical_dumps(runs) + "\n", encoding="utf-8")

    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    repaired = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    stamp = (repaired.get("map_content_migrations_v1") or {}).get("tier2_bridge") or {}
    ok, _ = validate_migration_stamp(stamp)
    assert ok is True
    assert stamp_is_degraded(repaired) is False
    bandit2 = next(a for a in stamp["tier2_anchors"] if a["template_key"] == "bandit_camp_01")
    assert (int(bandit2["x"]), int(bandit2["y"])) == (bx, by)
