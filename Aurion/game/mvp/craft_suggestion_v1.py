"""Craft-from-shards suggestion (Phase E): one-click CRAFT_HERO_GEAR_FROM_SHARDS."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


def _read_json(path: Path, default: dict) -> dict:
    if not path.is_file():
        return dict(default)
    obj = json.loads(path.read_text(encoding="utf-8"))
    return obj if isinstance(obj, dict) else dict(default)


def compute_craft_shard_suggestion(*, workdir: str, player_id: str) -> Optional[Dict[str, Any]]:
    """Suggest the first affordable shard recipe (common tier burns uncommon_shard)."""
    wd = Path(str(workdir))
    pid = str(player_id)
    hd = _read_json(wd / "heroes.json", {"items": []})
    for hero in hd.get("items") or []:
        if not isinstance(hero, dict) or str(hero.get("owner_id") or "") != pid:
            continue
        hid = str(hero.get("hero_id") or "")
        rs = hero.get("rarity_shards") if isinstance(hero.get("rarity_shards"), dict) else {}
        if int(rs.get("uncommon_shard") or 0) >= 1:
            return {
                "hero_id": hid,
                "rarity": "common",
                "label": "Vykovat common gear ze střepů",
            }
        if int(rs.get("rare_shard") or 0) >= 1:
            return {
                "hero_id": hid,
                "rarity": "uncommon",
                "label": "Vykovat uncommon gear ze střepů",
            }
    return None
