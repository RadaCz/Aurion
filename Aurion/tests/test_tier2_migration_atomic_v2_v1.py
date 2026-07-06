"""D1.3.1: tier-2 migration atomic world.json write + v1→v2 upgrade."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir
from game.world.map_content_migration_v1 import (
    MIGRATION_VERSION,
    apply_tier2_bridge_migration,
    tier2_migration_stamp,
)
from game.world.map_poi_anchors_v1 import tier2_anchors_for_seed


def _write_village(wd: Path, *, x: int, y: int) -> None:
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vdoc.setdefault("villages", {})["v1"] = {
        "owner_id": "p1",
        "x": int(x),
        "y": int(y),
        "name": "V",
        "resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10},
        "troops": {},
        "buildings": {},
    }
    (wd / "villages.json").write_text(canonical_dumps(vdoc) + "\n", encoding="utf-8")


def test_atomic_write_failure_leaves_world_byte_identical(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    before = (tmp_path / "world.json").read_bytes()
    world = json.loads(before.decode("utf-8"))
    from game.world.map_content_migration_v1 import _atomic_write_world_json

    calls = {"n": 0}
    real_replace = os.replace

    def _fail_once(src, dst):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("injected_replace_failure")
        return real_replace(src, dst)

    apply_tier2_bridge_migration(str(tmp_path), world=world, persist=False)
    with patch("os.replace", _fail_once):
        with pytest.raises(OSError):
            _atomic_write_world_json(tmp_path, world)

    assert (tmp_path / "world.json").read_bytes() == before
    _atomic_write_world_json(tmp_path, world)
    stamp = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))["map_content_migrations_v1"]["tier2_bridge"]
    assert int(stamp.get("version") or 0) == MIGRATION_VERSION


def test_v1_without_collision_keeps_coordinates(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    v1_stamp = tier2_migration_stamp(1, workdir=None)
    v1_stamp["version"] = 1
    world["map_content_migrations_v1"] = {"tier2_bridge": v1_stamp}
    (tmp_path / "world.json").write_text(canonical_dumps(world) + "\n", encoding="utf-8")

    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    world2 = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    stamp = (world2.get("map_content_migrations_v1") or {}).get("tier2_bridge") or {}
    assert int(stamp.get("version") or 0) == 2
    v1_coords = {(a["x"], a["y"], a["template_key"]) for a in v1_stamp["tier2_anchors"]}
    v2_coords = {(a["x"], a["y"], a["template_key"]) for a in stamp["tier2_anchors"]}
    assert v1_coords == v2_coords


def test_v1_with_collision_relocates_only_colliding_anchor(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    default_xy = tier2_anchors_for_seed(1)[0][:2]
    _write_village(tmp_path, x=default_xy[0], y=default_xy[1])

    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    v1_stamp = tier2_migration_stamp(1, workdir=None)
    v1_stamp["version"] = 1
    world["map_content_migrations_v1"] = {"tier2_bridge": v1_stamp}
    (tmp_path / "world.json").write_text(canonical_dumps(world) + "\n", encoding="utf-8")

    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    stamp = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))["map_content_migrations_v1"]["tier2_bridge"]
    bandit = next(a for a in stamp["tier2_anchors"] if a["template_key"] == "bandit_camp_01")
    shrine = next(a for a in stamp["tier2_anchors"] if a["template_key"] == "shrine_01")
    v1_shrine = next(a for a in v1_stamp["tier2_anchors"] if a["template_key"] == "shrine_01")
    assert (int(bandit["x"]), int(bandit["y"])) != default_xy
    assert (int(shrine["x"]), int(shrine["y"])) == (int(v1_shrine["x"]), int(v1_shrine["y"]))


def test_v2_repeat_is_byte_stable(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    first = (tmp_path / "world.json").read_bytes()
    apply_tier2_bridge_migration(str(tmp_path), persist=True)
    second = (tmp_path / "world.json").read_bytes()
    assert first == second
