from __future__ import annotations

import hashlib
from typing import Any, Dict


TERRAIN_TYPES = (
    "plains",
    "forest",
    "hills",
    "mountains",
    "swamp",
    "lake",
)


def stable_seed_int(world_seed: object) -> int:
    """Map-authoritative deterministic integer for numeric or legacy text seeds."""
    try:
        return int(world_seed)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        h = hashlib.sha256(str(world_seed).encode("utf-8")).hexdigest()
        return int(h[:8], 16)


_seed_int = stable_seed_int


# Deterministic flavor names for raidable camps, by tier. Display-only (raid logic
# uses type + tier, never the title) — gives the farm list Travian-like variety
# instead of 13 identical "NPC Camp" pins.
_CAMP_NAMES = {
    1: ("Bandit Camp", "Raider Hideout", "Smuggler Caravan", "Wolf Den"),
    2: ("Raider Outpost", "Marauder Warband", "Slaver Column", "Broken Fort"),
    3: ("Warlord's Stronghold", "Iron Legion Camp", "Plunderer Host", "Dread Citadel"),
}


def _camp_title(h: str, tier: int) -> str:
    names = _CAMP_NAMES.get(int(tier), _CAMP_NAMES[1])
    return names[int(h[16:24], 16) % len(names)]


def _poi_at(
    seed: int,
    x: int,
    y: int,
    *,
    workdir: str | None = None,
    poi_context: Any | None = None,
) -> Dict[str, Any] | None:
    from game.world.map_poi_resolver_v1 import resolve_poi_at

    return resolve_poi_at(seed, x, y, workdir=workdir, context=poi_context)


def _sha256_bytes(s: str) -> bytes:
    return hashlib.sha256(s.encode("utf-8")).digest()


def get_tile(
    x: int,
    y: int,
    world_seed: str,
    *,
    workdir: str | None = None,
    poi_context: Any | None = None,
) -> Dict[str, Any]:
    """Deterministically generate a tile on-demand.

    The tile is never stored globally; only occupancy is stored.

    Resources use Travian-like names (wood/clay/iron/crop) for UI;
    engine internally uses "food" so callers can map crop->food.
    """
    b = _sha256_bytes(f"{world_seed}:{int(x)}:{int(y)}")
    terrain = TERRAIN_TYPES[b[0] % len(TERRAIN_TYPES)]
    base = {
        "plains": (3, 3, 3, 3),
        "forest": (6, 2, 2, 2),
        "hills": (3, 3, 5, 2),
        "mountains": (2, 2, 7, 1),
        "swamp": (2, 4, 2, 4),
        "lake": (1, 2, 2, 7),
    }[terrain]

    # mild deterministic variance 0..2
    res = {
        "wood": int(base[0] + (b[1] % 3)),
        "clay": int(base[1] + (b[2] % 3)),
        "iron": int(base[2] + (b[3] % 3)),
        "crop": int(base[3] + (b[4] % 3)),
    }

    tile = {
        "x": int(x),
        "y": int(y),
        "terrain_type": terrain,
        "resources": res,
        "occupied_by": None,
    }
    poi = _poi_at(_seed_int(world_seed), x, y, workdir=workdir, poi_context=poi_context)
    if poi:
        tile["poi"] = poi
    return tile
