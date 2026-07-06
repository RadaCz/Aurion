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
