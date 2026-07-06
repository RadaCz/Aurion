"""Random-pool POI buckets (byte-identical to pre-D1.3 dungeon/mine placement)."""

from __future__ import annotations

import hashlib
from typing import Any, Dict

_CAMP_NAMES = {
    1: ("Bandit Camp", "Raider Hideout", "Smuggler Caravan", "Wolf Den"),
    2: ("Raider Outpost", "Marauder Warband", "Slaver Column", "Broken Fort"),
    3: ("Warlord's Stronghold", "Iron Legion Camp", "Plunderer Host", "Dread Citadel"),
}


def _camp_title(h: str, tier: int) -> str:
    names = _CAMP_NAMES.get(int(tier), _CAMP_NAMES[1])
    return names[int(h[16:24], 16) % len(names)]


def base_poi_at(seed: int, x: int, y: int) -> Dict[str, Any] | None:
    h = hashlib.sha256(f"poi|{int(seed)}|{int(x)}|{int(y)}".encode("utf-8")).hexdigest()
    n = int(h[:8], 16) % 10_000
    if n < 510:
        if n < 200:
            pool = ["ruins_01", "ruins_02"]
            sel = int(h[8:16], 16) % len(pool)
            key = pool[sel]
            tier_by_key = {
                "ruins_01": 1,
                "ruins_02": 1,
                "bandit_camp_01": 2,
                "shrine_01": 2,
                "cave_01": 3,
            }
            title_by_key = {
                "ruins_01": "Ruins",
                "ruins_02": "Ruins",
                "bandit_camp_01": "Bandit Camp",
                "shrine_01": "Shrine",
                "cave_01": "Cave",
            }
            return {
                "type": "dungeon",
                "key": key,
                "tier": int(tier_by_key.get(key, 1)),
                "title": str(title_by_key.get(key, key)),
            }
        if n < 230:
            tier = 1 + (int(h[8:16], 16) % 3)
            return {"type": "npc_camp", "tier": int(tier), "title": _camp_title(h, tier)}
        if n < 240:
            mine_types = ["wood_mine", "clay_pit", "iron_mine", "crop_field"]
            sel = int(h[8:16], 16) % len(mine_types)
            key = mine_types[sel]
            title_by_key = {
                "wood_mine": "Wood Mine",
                "clay_pit": "Clay Pit",
                "iron_mine": "Iron Mine",
                "crop_field": "Crop Field",
            }
            return {"type": "mine", "key": key, "tier": 1, "title": str(title_by_key.get(key, key))}
        tier = 1 + (int(h[8:16], 16) % 3)
        return {"type": "npc_camp", "tier": int(tier), "title": _camp_title(h, tier)}
    return None
