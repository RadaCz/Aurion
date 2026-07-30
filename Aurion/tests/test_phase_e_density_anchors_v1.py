"""LOCK (Phase E density, 2026-07-30) — T1 satellite anchors give the
early map 4 archetype-varied dungeons (tower/cave/beastden/crypt) in
addition to the T1 ruins random pool + the T2 (bandit/shrine) and T3
(dragon) anchors.

Owner brief 2026-07-29: "ukotvi na živé mapě víc dungeon templatů
napříč tiery (z 5 na ~8-10)". T1 chosen (not T2/T3) because it doesn't
touch the T2 migration validator (KNOWN_T2_TEMPLATE_KEYS) or the T3
slot — reversible, no persisted-world drift.

Pins:
  1. `tier1_bonus_anchors_for_seed` returns exactly 4 anchors and every
     key is a T1 archetype-carrying template.
  2. Anchors sit at Manhattan rings 13-16 — past the tutorial random-
     pool ruins cluster (rings ~6-8), before the T2 anchor ring — so
     the player meets archetype variety AFTER clearing the starter
     ruins, not on top of it. (First draft used rings 4-7 and stole
     the tutorial's first-dungeon slot with a beastden.)
  3. Anchors are deterministic per seed and never collide with T2/T3
     anchors or with each other.
  4. The resolver returns the correct POI (key + tier=1 + archetype)
     at each bonus anchor coord.
  5. Across the full anchored ladder (T1 satellites + T2 + T3), the
     player encounters ≥5 distinct archetypes.
"""

from __future__ import annotations

import pytest

from game.world.map_poi_anchors_v1 import (
    _ARCHETYPE_BY_KEY,
    _TIER_BY_KEY,
    _dungeon_poi,
    tier1_bonus_anchors_for_seed,
    tier2_anchors_for_seed,
    tier3_anchor_coord,
)
from game.world.map_poi_resolver_v1 import PoiResolverContext


EXPECTED_T1_BONUS_KEYS = ("watchtower_01", "mineshaft_01", "beastden_01", "crypt_01")
EXPECTED_T1_BONUS_ARCHETYPES = {"tower", "cave", "beastden", "crypt"}


# ─────────────────────────────────────────────────────────────────
# Invariant 1: 4 T1 bonus anchors, right keys/archetypes.
# ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("seed", [1, 7, 42, 1337, 99999])
def test_tier1_bonus_returns_four_expected_keys_v1(seed: int) -> None:
    anchors = tier1_bonus_anchors_for_seed(seed)
    assert len(anchors) == 4, (
        f"PHASE E DENSITY FAIL: seed={seed} produced {len(anchors)} T1 bonus "
        f"anchors, expected 4. Owner brief: 5→~8-10 anchored dungeons."
    )
    keys = tuple(a[2] for a in anchors)
    assert set(keys) == set(EXPECTED_T1_BONUS_KEYS), (
        f"PHASE E DENSITY FAIL: seed={seed} bonus keys {keys} != expected "
        f"{EXPECTED_T1_BONUS_KEYS}. Order-independent but the 4 archetypes "
        f"(tower/cave/beastden/crypt) MUST all appear."
    )


def test_every_bonus_key_is_t1_v1() -> None:
    for key in EXPECTED_T1_BONUS_KEYS:
        assert _TIER_BY_KEY.get(key) == 1, (
            f"PHASE E DENSITY FAIL: {key} tier is {_TIER_BY_KEY.get(key)}, must be 1. "
            f"Bonus anchors were placed T1 to avoid touching T2 migration or T3 slot."
        )


def test_every_bonus_key_has_distinct_archetype_v1() -> None:
    archs = {_ARCHETYPE_BY_KEY.get(k) for k in EXPECTED_T1_BONUS_KEYS}
    assert archs == EXPECTED_T1_BONUS_ARCHETYPES, (
        f"PHASE E DENSITY FAIL: bonus archetypes {archs} != "
        f"{EXPECTED_T1_BONUS_ARCHETYPES}. The point of these anchors is early "
        f"archetype variety — a duplicate defeats the purpose."
    )


# ─────────────────────────────────────────────────────────────────
# Invariant 2: rings 13-16 (near start, before T2 rings 8-20).
# ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("seed", [1, 7, 42, 1337])
def test_bonus_anchors_within_near_start_rings_v1(seed: int) -> None:
    anchors = tier1_bonus_anchors_for_seed(seed)
    for ax, ay, key in anchors:
        ring = abs(int(ax)) + abs(int(ay))
        assert 13 <= ring <= 16, (
            f"PHASE E DENSITY FAIL: seed={seed} bonus {key} at ({ax},{ay}) "
            f"ring={ring} outside 8..11. Rings 13-16 sit past the tutorial "
            f"random-pool ruins cluster (rings ~6-8) but well before the "
            f"far T2 anchor slots (rings up to ~20) — the player meets "
            f"archetype variety AFTER clearing the starter ruins, not on "
            f"top of it. (First draft used rings 4-7 and stole the "
            f"tutorial's first-dungeon slot with a beastden — proven live.)"
        )


# ─────────────────────────────────────────────────────────────────
# Invariant 3: deterministic + collision-free vs T2/T3 + self.
# ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("seed", [1, 7, 42, 1337])
def test_bonus_anchors_are_deterministic_v1(seed: int) -> None:
    """Same seed → identical anchors (Aurion determinism principle)."""
    a = tier1_bonus_anchors_for_seed(seed)
    b = tier1_bonus_anchors_for_seed(seed)
    assert a == b, (
        f"PHASE E DETERMINISM FAIL: seed={seed} produced different "
        f"bonus anchors on two calls:\n  first={a}\n  second={b}"
    )


@pytest.mark.parametrize("seed", [1, 7, 42, 1337, 99999])
def test_bonus_anchors_do_not_collide_v1(seed: int) -> None:
    """No two bonus anchors share coords; none collide with T2 anchors
    or the T3 anchor; none sit on origin."""
    bonus_coords = {(a[0], a[1]) for a in tier1_bonus_anchors_for_seed(seed)}
    assert len(bonus_coords) == 4, (
        f"PHASE E DENSITY FAIL: seed={seed} bonus anchors overlap themselves "
        f"({bonus_coords})."
    )
    assert (0, 0) not in bonus_coords, "bonus anchor placed on start village origin"

    t3xy = tier3_anchor_coord(seed)
    assert (t3xy[0], t3xy[1]) not in bonus_coords, (
        f"seed={seed} T1 bonus overlaps T3 anchor at {t3xy}"
    )
    t2_coords = {(a[0], a[1]) for a in tier2_anchors_for_seed(seed)}
    overlap = bonus_coords & t2_coords
    assert not overlap, f"seed={seed} T1 bonus overlaps T2 anchors at {overlap}"


# ─────────────────────────────────────────────────────────────────
# Invariant 4: resolver returns right POI at each bonus coord.
# ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("seed", [1, 7, 42, 1337])
def test_resolver_returns_bonus_poi_at_anchor_coords_v1(seed: int) -> None:
    ctx = PoiResolverContext.seed_only(seed)
    for ax, ay, key in tier1_bonus_anchors_for_seed(seed):
        poi = ctx.resolve_at(int(ax), int(ay))
        assert poi is not None, (
            f"PHASE E RESOLVER FAIL: seed={seed} ({ax},{ay}) returned None; "
            f"expected {key} POI."
        )
        assert poi.get("type") == "dungeon", f"bonus POI type={poi.get('type')} not dungeon"
        assert poi.get("key") == key, (
            f"bonus POI at ({ax},{ay}) has key={poi.get('key')}, expected {key}"
        )
        assert int(poi.get("tier") or 0) == 1, f"bonus POI tier={poi.get('tier')} not 1"
        expected_arch = _ARCHETYPE_BY_KEY[key]
        assert poi.get("archetype") == expected_arch, (
            f"bonus POI archetype={poi.get('archetype')} != {expected_arch} — "
            f"D-dungeons wire regressed for T1 satellites."
        )


# ─────────────────────────────────────────────────────────────────
# Invariant 5: anchored ladder covers ≥5 archetypes.
# ─────────────────────────────────────────────────────────────────

def test_anchored_ladder_covers_five_or_more_archetypes_v1() -> None:
    """Across every key in _TIER_BY_KEY (all anchored templates: T1
    ruins + T1 bonuses + T2 + T3), the archetype set must be ≥5. Before
    Phase E it was 4 (ruins/beastden/crypt/dragon); now the T1 bonuses
    add tower + cave and lift it to 6."""
    keys = tuple(_TIER_BY_KEY.keys())
    archs = {_ARCHETYPE_BY_KEY.get(k) for k in keys if _ARCHETYPE_BY_KEY.get(k)}
    assert len(archs) >= 5, (
        f"PHASE E DENSITY FAIL: anchored ladder covers only {len(archs)} "
        f"archetypes ({sorted(archs)}). Owner target: 5-6."
    )


def test_anchored_key_count_grew_v1() -> None:
    """Regression floor: at least 8 keys in _TIER_BY_KEY (was 5 pre-E,
    now 9 with the 4 T1 bonuses). If a future refactor drops below 8
    the density work was undone."""
    assert len(_TIER_BY_KEY) >= 8, (
        f"PHASE E DENSITY FAIL: _TIER_BY_KEY has {len(_TIER_BY_KEY)} keys "
        f"(was 5 pre-E, target 8-10 post-E). Someone deleted anchor keys."
    )
