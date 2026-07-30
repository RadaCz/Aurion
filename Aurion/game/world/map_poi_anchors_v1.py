"""Deterministic POI anchor overlay (additive; does not move random-pool POIs)."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Any, Dict, List, Tuple

from game.world.map_generator_buckets import base_poi_at

_TIER_BY_KEY = {
    "ruins_01": 1,
    "ruins_02": 1,
    # Phase-E density (2026-07-30): 4 additional T1 dungeon templates now
    # get seed-anchored positions so the early map shows all 5 archetypes
    # (ruins/tower/cave/beastden/crypt), not only ruins. These are T1 so
    # they don't disturb the T2 migration (KNOWN_T2_TEMPLATE_KEYS in
    # map_poi_resolver_v1.py) or the T3 slot.
    "watchtower_01": 1,
    "mineshaft_01": 1,
    "beastden_01": 1,
    "crypt_01": 1,
    "bandit_camp_01": 2,
    "shrine_01": 2,
    "cave_01": 3,
}
_TITLE_BY_KEY = {
    "ruins_01": "Ruins",
    "ruins_02": "Ruins",
    "watchtower_01": "Watchtower",
    "mineshaft_01": "Mineshaft",
    "beastden_01": "Beast Den",
    "crypt_01": "Old Crypt",
    "bandit_camp_01": "Bandit Camp",
    "shrine_01": "Shrine",
    "cave_01": "Dragon Lair",
}
# D-dungeons (2026-07-29): archetype tag on POIs so DUNGEON_RAID picks
# the right enemy composition + flavor. Prior to this map, `_dungeon_poi`
# didn't set the archetype field, so `apply_dungeon_raid` defaulted every
# dungeon to "ruins" — Phase B's differentiation shipped dead.
#
# Phase-E density (2026-07-30): the T1 roster is now anchored too
# (4 new keys), so the early map shows all 5 archetypes at T1 plus
# beastden/crypt at T2 and dragon at T3 — 6 distinct archetypes across
# the anchored ladder.
#
# The remaining 5 roster-ready keys stay for future scope growth.
# `create_dungeon_enemy_squad` + `dungeon_rooms_v1.json` know all 6
# archetypes.
_ARCHETYPE_BY_KEY = {
    # anchored today:
    "ruins_01":         "ruins",
    "ruins_02":         "ruins",
    "watchtower_01":    "tower",       # Phase-E density
    "mineshaft_01":     "cave",        # Phase-E density
    "beastden_01":      "beastden",    # Phase-E density
    "crypt_01":         "crypt",       # Phase-E density
    "bandit_camp_01":   "beastden",
    "shrine_01":        "crypt",
    "cave_01":          "dragon",
    # roster-ready (unanchored):
    "ruins_03":         "ruins",
    "ruins_04":         "ruins",
    "sunkentemple_01":  "crypt",
    "darkforge_01":     "dragon",
    "dragonlair_01":    "dragon",
}


def tier3_anchor_coord(seed: int) -> Tuple[int, int]:
    ah = hashlib.sha256(f"poi_anchor|{int(seed)}".encode("utf-8")).hexdigest()
    ax = (int(ah[:8], 16) % 61) - 30
    ay = (int(ah[8:16], 16) % 61) - 30
    return int(ax), int(ay)


def _manhattan_ring_points(ring: int) -> List[Tuple[int, int]]:
    if ring <= 0:
        return [(0, 0)]
    out: List[Tuple[int, int]] = []
    for x in range(-ring, ring + 1):
        for y in range(-ring, ring + 1):
            if abs(x) + abs(y) == ring:
                out.append((x, y))
    return sorted(out)


def _pick_t2_anchor(seed: int, tag: str, reserved: set[Tuple[int, int]]) -> Tuple[int, int]:
    for attempt in range(4000):
        hx = hashlib.sha256(f"{tag}|{int(seed)}|{attempt}".encode("utf-8")).hexdigest()
        ring = 8 + (int(hx[0:4], 16) % 13)
        pts = _manhattan_ring_points(ring)
        x, y = pts[int(hx[4:12], 16) % len(pts)]
        if (x, y) in reserved:
            continue
        if x == 0 and y == 0:
            continue
        if base_poi_at(seed, x, y) is not None:
            continue
        return int(x), int(y)
    raise RuntimeError(f"no free tier-2 anchor for seed={seed} tag={tag}")


@lru_cache(maxsize=256)
def tier2_anchors_for_seed(seed: int) -> Tuple[Tuple[int, int, str], ...]:
    reserved: set[Tuple[int, int]] = {tier3_anchor_coord(seed)}
    bandit_xy = _pick_t2_anchor(seed, "poi_t2_bandit_anchor", reserved)
    reserved.add(bandit_xy)
    shrine_xy = _pick_t2_anchor(seed, "poi_t2_shrine_anchor", reserved)
    return (
        (bandit_xy[0], bandit_xy[1], "bandit_camp_01"),
        (shrine_xy[0], shrine_xy[1], "shrine_01"),
    )


# Phase-E density (2026-07-30, tuned same day; re-tuned 2026-07-30):
# T1 satellite anchors.
#
# Placed at rings 13-16 — well past the tutorial's random-pool ruins
# cluster (which lives at rings ~6-8) AND past the test-common village
# spawn coords (many tests REGISTER villages at (5,5)/(5,0)/(9,0)/etc.
# which are rings 5-11). At rings 13-16 the anchors don't step on
# canonical test spawn tiles.
#
# Ring history:
#   Draft 1 (rings 4-7): beastden landed at (3,-2) ring 5 for seed 1,
#     stealing the tutorial's first-dungeon slot from ruins. Tutorial
#     bled at t2_complete_dungeon_run.
#   Draft 2 (rings 8-11): watchtower landed at (5,5) for seed 1,
#     blocking REGISTER commands 22 dev-lane tests use (5,5) as the
#     canonical spawn coord). REGISTER got tile_has_persisted_poi.
#   Draft 3 (rings 13-16): past both hazards. Random-pool ruins stay
#     the closest dungeon to origin (tutorial safe); test-common
#     spawn zone stays free; T2 anchor ring (8-20) still overlaps
#     but 2 T2 anchors in a big ring is easy to route around.
#
# The tag names are stable and per-key so the same seed always resolves
# the same (x,y) for the same template, even if a future edit adds/
# removes another T1 template — no reshuffling of existing coordinates.
_T1_BONUS_KEYS: Tuple[Tuple[str, str], ...] = (
    ("poi_t1_watchtower_anchor", "watchtower_01"),
    ("poi_t1_mineshaft_anchor",  "mineshaft_01"),
    ("poi_t1_beastden_anchor",   "beastden_01"),
    ("poi_t1_crypt_anchor",      "crypt_01"),
)


def _pick_t1_bonus_anchor(seed: int, tag: str, reserved: set[Tuple[int, int]]) -> Tuple[int, int]:
    """Deterministic T1 satellite anchor (rings 13-16).

    Rings 13-16 sit past both the tutorial-adjacent random-pool ruins
    cluster (~rings 6-8) AND the test-common spawn zone (rings 0-12
    where dev-lane tests routinely REGISTER villages at (0,0), (5,5),
    (5,0), (9,0), (10,10), (11,0), (12,0) etc.). Player meets archetype
    variety once they've cleared the tutorial's starter dungeon and are
    pushing outward, not on top of anything a fresh village would want.

    Rejects the origin, any reserved coord (start village, other
    anchors, prior bonuses), and any tile whose base_poi_at random pool
    already emits a POI — the bonus overlay must not replace an existing
    random POI, only fill empty tiles.
    """
    for attempt in range(4000):
        hx = hashlib.sha256(f"{tag}|{int(seed)}|{attempt}".encode("utf-8")).hexdigest()
        ring = 13 + (int(hx[0:4], 16) % 4)  # rings 13..16 inclusive
        pts = _manhattan_ring_points(ring)
        x, y = pts[int(hx[4:12], 16) % len(pts)]
        if (x, y) in reserved:
            continue
        if x == 0 and y == 0:
            continue
        if base_poi_at(seed, x, y) is not None:
            continue
        return int(x), int(y)
    raise RuntimeError(f"no free tier-1 bonus anchor for seed={seed} tag={tag}")


@lru_cache(maxsize=256)
def tier1_bonus_anchors_for_seed(seed: int) -> Tuple[Tuple[int, int, str], ...]:
    """4 T1 satellite dungeon anchors (tower/cave/beastden/crypt).

    Reserved against: start village origin, T3 anchor, both T2 anchors,
    and each prior T1 bonus (no two anchors ever share a tile). Result
    is deterministic per seed and cached.
    """
    reserved: set[Tuple[int, int]] = {(0, 0), tier3_anchor_coord(seed)}
    for ax, ay, _key in tier2_anchors_for_seed(seed):
        reserved.add((int(ax), int(ay)))
    out: list[Tuple[int, int, str]] = []
    for tag, key in _T1_BONUS_KEYS:
        xy = _pick_t1_bonus_anchor(seed, tag, reserved)
        reserved.add(xy)
        out.append((xy[0], xy[1], key))
    return tuple(out)


def _dungeon_poi(key: str) -> Dict[str, Any]:
    k = str(key)
    return {
        "type": "dungeon",
        "key": k,
        "tier": int(_TIER_BY_KEY.get(k, 1)),
        "title": str(_TITLE_BY_KEY.get(k, k)),
        # D-dungeons wire: apply_dungeon_raid reads this to pick enemy
        # composition + room flavor. Absent value defaults to "ruins" on
        # the reader side, so any newly-anchored POI whose key isn't in
        # _ARCHETYPE_BY_KEY still boots — just as the baseline archetype.
        "archetype": str(_ARCHETYPE_BY_KEY.get(k, "ruins")),
    }


def poi_at(seed: int, x: int, y: int) -> Dict[str, Any] | None:
    from game.world.map_poi_resolver_v1 import resolve_poi_at

    return resolve_poi_at(seed, x, y, workdir=None)
