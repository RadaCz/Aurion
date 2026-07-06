"""D1.3.1: collision-aware tier-2 migration and world POI authority."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir
from game.world.map_content_migration_v1 import (
    apply_tier2_bridge_migration,
    compute_world_tier2_anchors,
    ensure_tier2_bridge_for_world,
)
from game.world.map_generator import get_tile
from game.world.map_poi_anchors_v1 import tier2_anchors_for_seed

REPO = Path(__file__).resolve().parents[1]


def _write_village(wd: Path, *, vid: str, x: int, y: int, owner: str = "p1") -> None:
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vdoc.setdefault("villages", {})[vid] = {
        "owner_id": owner,
        "x": int(x),
        "y": int(y),
        "name": "V",
        "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100},
        "troops": {"militia": 5},
        "buildings": {},
    }
    (wd / "villages.json").write_text(canonical_dumps(vdoc) + "\n", encoding="utf-8")


def _active_run(wd: Path, *, x: int, y: int, tier: int = 2) -> None:
    doc = {
        "schema": "dungeon_runs_v1",
        "runs": {
            "run_p1_xy": {
                "run_id": "run_p1_xy",
                "player_id": "p1",
                "x": int(x),
                "y": int(y),
                "tier": int(tier),
                "room": 2,
                "status": "ACTIVE",
                "key_consumed": True,
            }
        },
    }
    (wd / "dungeon_runs.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")


def test_village_on_default_bandit_anchor_relocates_on_migration(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    default_xy = tier2_anchors_for_seed(1)[0][:2]
    _write_village(tmp_path, vid="v_col", x=default_xy[0], y=default_xy[1])

    assert apply_tier2_bridge_migration(str(tmp_path)) is False
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    stamp = (world.get("map_content_migrations_v1") or {}).get("tier2_bridge") or {}
    bandit = next(a for a in stamp["tier2_anchors"] if a["template_key"] == "bandit_camp_01")
    relocated = (int(bandit["x"]), int(bandit["y"]))
    assert relocated != default_xy
    assert abs(relocated[0]) + abs(relocated[1]) == abs(default_xy[0]) + abs(default_xy[1])

    poi = (get_tile(relocated[0], relocated[1], "1", workdir=str(tmp_path)) or {}).get("poi") or {}
    assert str(poi.get("key") or "") == "bandit_camp_01"
    home_poi = (get_tile(default_xy[0], default_xy[1], "1", workdir=str(tmp_path)) or {}).get("poi") or {}
    assert str(home_poi.get("key") or "") != "bandit_camp_01"

    first = (tmp_path / "world.json").read_bytes()
    assert apply_tier2_bridge_migration(str(tmp_path)) is True
    assert (tmp_path / "world.json").read_bytes() == first


def test_active_run_pins_default_anchor_even_with_other_collision(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    default_xy = tier2_anchors_for_seed(1)[0][:2]
    _active_run(tmp_path, x=default_xy[0], y=default_xy[1])

    apply_tier2_bridge_migration(str(tmp_path))
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    bandit = next(
        a for a in (world.get("map_content_migrations_v1") or {}).get("tier2_bridge", {}).get("tier2_anchors", [])
        if a["template_key"] == "bandit_camp_01"
    )
    assert (int(bandit["x"]), int(bandit["y"])) == default_xy
    poi = (get_tile(default_xy[0], default_xy[1], "1", workdir=str(tmp_path)) or {}).get("poi") or {}
    assert int(poi.get("tier") or 0) == 2


def test_migration_stamp_frozen_on_restart(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    _write_village(tmp_path, vid="v_col", x=0, y=18)
    ensure_tier2_bridge_for_world(str(tmp_path), map_radius=15)
    first_stamp = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    ensure_tier2_bridge_for_world(str(tmp_path), map_radius=15)
    second_stamp = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    assert first_stamp["map_content_migrations_v1"] == second_stamp["map_content_migrations_v1"]


def test_compute_world_tier2_anchors_differs_from_seed_when_village_blocks(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    default = tier2_anchors_for_seed(1)
    _write_village(tmp_path, vid="v1", x=default[0][0], y=default[0][1])
    world_anchors = compute_world_tier2_anchors(tmp_path, 1)
    seed_coords = {(a[0], a[1]) for a in default}
    world_coords = {(a["x"], a["y"]) for a in world_anchors}
    assert world_coords != seed_coords
