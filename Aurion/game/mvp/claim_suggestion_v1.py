"""Claim suggestion (v662 Stage 2): the next FREE tile the player can claim (territory growth).

The first-hour quest chain asks the player to claim 1 / 3 / 5 tiles, but the player should not have to
guess where. Given the village position, the tiles already owned, and which tiles are occupied by a
village, this emits the nearest claimable tile so the player_flow can offer a one-click CLAIM_TILE.

A tile is claimable when it is Manhattan-1 adjacent to the village or an already-claimed tile, is not
already owned by anyone, and is not occupied by a village (CLAIM_TILE is free — no resource cost).

Pure + deterministic (no IO): golden-safe and unit-testable.
"""

from __future__ import annotations

from typing import Dict, Optional, Set, Tuple


def _parse_tile_key(k: object) -> Optional[Tuple[int, int]]:
    """Return (x, y) for a comma-separated tile key, or None if malformed."""
    parts = str(k).split(",")
    if len(parts) != 2:
        return None
    xs, ys = parts[0].strip(), parts[1].strip()
    if not xs or not ys:
        return None
    if not (xs.lstrip("-").isdigit() and ys.lstrip("-").isdigit()):
        return None
    return int(xs), int(ys)


def compute_claim_suggestion(
    *,
    village_xy: Optional[Tuple[int, int]],
    tile_owners: Dict[str, str],
    occupied_xy: Set[Tuple[int, int]],
    player_id: str,
) -> Optional[Dict[str, int]]:
    """Return {"x","y","tiles_owned"} of the nearest claimable frontier tile, or None if there is none."""
    if not village_xy:
        return None
    cx, cy = int(village_xy[0]), int(village_xy[1])
    owned: Set[Tuple[int, int]] = {(cx, cy)}
    taken: Set[Tuple[int, int]] = set()
    for k, owner in (tile_owners or {}).items():
        parsed = _parse_tile_key(k)
        if parsed is None:
            continue
        tx, ty = parsed
        taken.add((tx, ty))
        if str(owner or "") == str(player_id):
            owned.add((tx, ty))

    occ = occupied_xy or set()
    frontier: Set[Tuple[int, int]] = set()
    for (ox, oy) in owned:
        for (nx, ny) in ((ox + 1, oy), (ox - 1, oy), (ox, oy + 1), (ox, oy - 1)):
            t = (nx, ny)
            if t in owned or t in taken or t in occ:
                continue
            frontier.add(t)
    if not frontier:
        return None
    best = min(frontier, key=lambda t: (abs(t[0] - cx) + abs(t[1] - cy), t[0], t[1]))
    return {"x": int(best[0]), "y": int(best[1]), "tiles_owned": len(owned)}
