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


def _recipe_need(token: str) -> int:
    """Shards the recipe actually consumes (gear law), fail-closed to 1.

    2026-07-20 regression: this module used to suggest a craft at >= 1 shard
    while the engine recipe needs 10-12 (tick_runner:4754-4758), so the guided
    rail's primary CTA was rejected forever (shard_recipe_missing_shards, 289x
    in one corridor run). A suggestion must only exist when the craft can
    actually succeed.
    """
    try:
        from game.gear.gear_law import load_gear_law_contract, hero_shard_recipe_required
        law = load_gear_law_contract(repo_root=Path(__file__).resolve().parents[2])
        return max(1, int(hero_shard_recipe_required(law=law, token=str(token)) or 1))
    except (OSError, ValueError, TypeError, KeyError, ImportError, AssertionError):
        return 1


def compute_craft_shard_suggestion(*, workdir: str, player_id: str) -> Optional[Dict[str, Any]]:
    """Suggest the first AFFORDABLE shard recipe (have >= gear-law need)."""
    wd = Path(str(workdir))
    pid = str(player_id)
    hd = _read_json(wd / "heroes.json", {"items": []})
    for hero in hd.get("items") or []:
        if not isinstance(hero, dict) or str(hero.get("owner_id") or "") != pid:
            continue
        hid = str(hero.get("hero_id") or "")
        rs = hero.get("rarity_shards") if isinstance(hero.get("rarity_shards"), dict) else {}
        # (token consumed, rarity crafted) — mirrors gear-law salvage/craft pairing.
        for token, rarity in (("uncommon_shard", "common"), ("rare_shard", "uncommon")):
            have = int(rs.get(token) or 0)
            need = _recipe_need(token)
            if have >= need:
                return {
                    "hero_id": hid,
                    "rarity": rarity,
                    "label": f"Forge {rarity} gear from shards",
                    "label_key": "flow.craft_shards",
                    "have": have,
                    "need": need,
                }
    return None
