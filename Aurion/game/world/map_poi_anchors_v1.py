"""Deterministic POI anchor overlay (additive; does not move random-pool POIs)."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Any, Dict, List, Tuple

from game.world.map_generator_buckets import base_poi_at

_TIER_BY_KEY = {
    "ruins_01": 1,
    "ruins_02": 1,
    "bandit_camp_01": 2,
    "shrine_01": 2,
    "cave_01": 3,
}
_TITLE_BY_KEY = {
    "ruins_01": "Ruins",
    "ruins_02": "Ruins",
    "bandit_camp_01": "Bandit Camp",
    "shrine_01": "Shrine",
    "cave_01": "Cave",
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


def _dungeon_poi(key: str) -> Dict[str, Any]:
    k = str(key)
    return {
        "type": "dungeon",
        "key": k,
        "tier": int(_TIER_BY_KEY.get(k, 1)),
        "title": str(_TITLE_BY_KEY.get(k, k)),
    }


def poi_at(seed: int, x: int, y: int) -> Dict[str, Any] | None:
    from game.world.map_poi_resolver_v1 import resolve_poi_at

    return resolve_poi_at(seed, x, y, workdir=None)
