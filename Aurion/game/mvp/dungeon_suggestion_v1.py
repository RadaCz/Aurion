"""Dungeon suggestion (Phase D): nearest scouted dungeon for one-click DUNGEON_ENTER.

Pure + deterministic — uses map_guidance output (already fog-safe).
"""

from __future__ import annotations

from typing import Any, Dict, Optional


def compute_dungeon_suggestion(
    *,
    map_guidance: Optional[Dict[str, Any]],
    keys_owned: Optional[Dict[str, int]] = None,
    require_key: bool = False,
) -> Optional[Dict[str, int]]:
    """Return {"x","y"} for the recommended dungeon tile, or None."""
    mg = map_guidance if isinstance(map_guidance, dict) else {}
    tgt = mg.get("recommended_target") if isinstance(mg.get("recommended_target"), dict) else None
    if not tgt or str(tgt.get("kind") or "") != "dungeon":
        return None
    tile = tgt.get("tile") if isinstance(tgt.get("tile"), dict) else None
    if not tile or tile.get("x") is None or tile.get("y") is None:
        return None
    if require_key:
        keys = keys_owned if isinstance(keys_owned, dict) else {}
        has_key = any("key/dungeon" in str(k) and int(v or 0) > 0 for k, v in keys.items())
        if not has_key:
            return None
    return {"x": int(tile["x"]), "y": int(tile["y"])}


_NEAREST_DUNGEON_CACHE: dict = {}


def nearest_dungeon_tile(world_seed: str, origin_x: int, origin_y: int,
                         radius: int = 12) -> Optional[Dict[str, int]]:
    """Nearest dungeon POI by manhattan distance — deterministic map sweep.

    P5 (2026-07-20): map_guidance only recommends a dungeon once SCANNED, so a
    player holding a key but no intel had no way to be routed anywhere. This is
    the scan TARGET the guided rail sends the scout to. Pure function of the
    procedural map (get_tile), memoized per (seed, origin, radius).
    """
    key = (str(world_seed), int(origin_x), int(origin_y), int(radius))
    if key in _NEAREST_DUNGEON_CACHE:
        return _NEAREST_DUNGEON_CACHE[key]
    try:
        from game.world.map_generator import get_tile
    except ImportError:
        return None
    best = None
    for x in range(int(origin_x) - radius, int(origin_x) + radius + 1):
        for y in range(int(origin_y) - radius, int(origin_y) + radius + 1):
            t = get_tile(x, y, str(world_seed))
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
                d = abs(x - int(origin_x)) + abs(y - int(origin_y))
                cand = (d, x, y)
                if best is None or cand < best:
                    best = cand
    out = {"x": best[1], "y": best[2]} if best else None
    _NEAREST_DUNGEON_CACHE[key] = out
    return out
