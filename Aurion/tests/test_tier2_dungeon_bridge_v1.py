"""D1.3A: additive deterministic tier-2 dungeon bridge."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir
from game.world.map_content_migration_v1 import apply_tier2_bridge_migration, tier2_migration_stamp
from game.world.map_generator import get_tile
from game.world.map_generator_buckets import base_poi_at
from game.world.map_poi_anchors_v1 import tier2_anchors_for_seed, tier3_anchor_coord

REPO = Path(__file__).resolve().parents[1]
SEEDS = (1, 42, 99)

# Golden tier-1 dungeon tiles (seed 1) — must remain byte-identical after T2 overlay.
GOLDEN_T1_SEED1 = (
    {"x": 6, "y": 0, "key": "ruins_02", "tier": 1},
    {"x": -6, "y": -1, "key": "ruins_02", "tier": 1},
)


def _scan_t2(seed: int, radius: int = 30) -> list[dict]:
    out: list[dict] = []
    for y in range(-radius, radius + 1):
        for x in range(-radius, radius + 1):
            poi = (get_tile(x, y, str(seed)) or {}).get("poi") or {}
            if str(poi.get("type") or "") == "dungeon" and int(poi.get("tier") or 0) == 2:
                out.append({"x": x, "y": y, "key": str(poi.get("key") or "")})
    return sorted(out, key=lambda d: (d["y"], d["x"], d["key"]))


@pytest.mark.parametrize("seed", SEEDS)
def test_tier2_world_has_bandit_shrine_and_two_dungeons(seed: int) -> None:
    t2 = _scan_t2(seed)
    keys = {d["key"] for d in t2}
    assert "bandit_camp_01" in keys
    assert "shrine_01" in keys
    assert len(t2) >= 2


@pytest.mark.parametrize("seed", SEEDS)
def test_tier3_anchor_unchanged(seed: int) -> None:
    x, y = tier3_anchor_coord(seed)
    poi = (get_tile(x, y, str(seed)) or {}).get("poi") or {}
    assert str(poi.get("key") or "") == "cave_01"
    assert int(poi.get("tier") or 0) == 3


def test_seed1_golden_t1_dungeons_unchanged() -> None:
    for g in GOLDEN_T1_SEED1:
        poi = (get_tile(g["x"], g["y"], "1") or {}).get("poi") or {}
        assert str(poi.get("key") or "") == g["key"]
        assert int(poi.get("tier") or 0) == g["tier"]


@pytest.mark.parametrize("seed", SEEDS)
def test_tier2_anchors_on_empty_base_tiles(seed: int) -> None:
    t3 = tier3_anchor_coord(seed)
    for ax, ay, key in tier2_anchors_for_seed(seed):
        assert (ax, ay) != t3
        assert base_poi_at(seed, ax, ay) is None
        poi = (get_tile(ax, ay, str(seed)) or {}).get("poi") or {}
        assert str(poi.get("key") or "") == key
        assert int(poi.get("tier") or 0) == 2


def test_tier2_bandit_and_shrine_distinct_coords_seed1() -> None:
    anchors = tier2_anchors_for_seed(1)
    assert len(anchors) == 2
    assert anchors[0][:2] != anchors[1][:2]


@pytest.mark.parametrize("seed", SEEDS)
def test_tier2_midgame_ring_reachable(seed: int) -> None:
    for ax, ay, _ in tier2_anchors_for_seed(seed):
        dist = abs(ax) + abs(ay)
        assert 8 <= dist <= 22, (seed, ax, ay, dist)


@pytest.mark.parametrize("seed", SEEDS)
def test_map_generator_byte_identical_replay(seed: int) -> None:
    tiles_a = [canonical_dumps(get_tile(x, y, str(seed))) for y in range(-25, 26) for x in range(-25, 26)]
    tiles_b = [canonical_dumps(get_tile(x, y, str(seed))) for y in range(-25, 26) for x in range(-25, 26)]
    assert tiles_a == tiles_b


def test_tier2_migration_idempotent_byte_stable(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    wp = tmp_path / "world.json"
    before = wp.read_bytes()
    assert apply_tier2_bridge_migration(str(tmp_path)) is False
    first = wp.read_bytes()
    assert apply_tier2_bridge_migration(str(tmp_path)) is True
    second = wp.read_bytes()
    assert first == second
    assert before != first
    doc = json.loads(first.decode("utf-8"))
    stamp = (doc.get("map_content_migrations_v1") or {}).get("tier2_bridge") or {}
    assert stamp.get("tier2_anchors") == tier2_migration_stamp(1)["tier2_anchors"]


def test_tier2_migration_stamp_matches_anchors() -> None:
    for seed in SEEDS:
        stamp = tier2_migration_stamp(seed)
        assert stamp["tier3_anchor"]["x"] == tier3_anchor_coord(seed)[0]
        assert stamp["tier3_anchor"]["y"] == tier3_anchor_coord(seed)[1]
        stamped = {(a["x"], a["y"], a["template_key"]) for a in stamp["tier2_anchors"]}
        anchored = {(a[0], a[1], a[2]) for a in tier2_anchors_for_seed(seed)}
        assert stamped == anchored


def test_tier2_anchor_coords_seed_contract() -> None:
    """Pinned coordinates for representative seeds (regression guard)."""
    expected = {
        1: {
            "bandit": (0, 18, "bandit_camp_01"),
            "shrine": (11, 8, "shrine_01"),
            "t3": (-14, -21),
        },
        42: {
            "bandit": (-18, 2, "bandit_camp_01"),
            "shrine": (-2, -18, "shrine_01"),
            "t3": (21, -28),
        },
        99: {
            "bandit": (-9, -4, "bandit_camp_01"),
            "shrine": (-1, -13, "shrine_01"),
            "t3": (7, -25),
        },
    }
    for seed, want in expected.items():
        anchors = tier2_anchors_for_seed(seed)
        assert anchors[0] == want["bandit"]
        assert anchors[1] == want["shrine"]
        assert tier3_anchor_coord(seed) == want["t3"]
