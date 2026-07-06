"""Hero gear UI projection v1 (D2) — server-derived, read-only.

Everything the Army gear panel renders comes from here so the client never
derives economic or combat truth:

- inventory_projection: per-player equipped slots + stash with server-computed
  damage_bonus_pct, equipped and can_salvage flags,
- combat_projection: total equipped damage bonus (mirror of the value dungeon
  raids actually apply, via hero_gear_combat_v1),
- crafting_projection: shard balances and per-rarity recipes with
  need/have/craftable, straight from the Gear Law contract.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from game.gear.hero_gear_state_v1 import HERO_GEAR_SLOTS, equipped_map
from game.gear.hero_gear_combat_v1 import (
    equipped_damage_summary,
    item_damage_bonus_pct,
    load_affix_contract,
)


def _read_json(path: Path, default: Any) -> Any:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if obj is not None else default
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return default


def _inv_doc(wd: Path) -> Dict[str, Any]:
    doc = _read_json(wd / "inventory.json", {})
    return doc if isinstance(doc, dict) else {}


def inventory_projection(*, workdir: str, player_id: str, repo_root: Path,
                         stash_limit: int = 200) -> Dict[str, Any]:
    """UI inventory block: {schema, equipped: {slot: {...}}, stash: [...]}."""
    wd = Path(workdir)
    doc = _inv_doc(wd)
    affixes = load_affix_contract(repo_root=repo_root)
    pid = str(player_id)
    eq_map = equipped_map(doc, pid)
    equipped_ids = set(eq_map.values())
    gear_contract = _read_json(repo_root / "game" / "content" / "gear_v1.json", {})
    templates = gear_contract.get("gear_templates") if isinstance(gear_contract, dict) else []
    template_names = {
        str(template.get("id") or ""): str(template.get("name") or "")
        for template in templates if isinstance(template, dict)
    }

    items = doc.get("items") if isinstance(doc.get("items"), list) else []
    owned: List[Dict[str, Any]] = []
    for it in items:
        if isinstance(it, dict) and str(it.get("owner_id") or "") == pid:
            owned.append(it)

    def _entry(it: Dict[str, Any]) -> Dict[str, Any]:
        iid = str(it.get("item_id") or it.get("id") or "")
        item_key = str(it.get("key") or "")
        projected_name = str(it.get("name") or "").strip()
        if not projected_name or projected_name in {item_key, iid}:
            projected_name = template_names.get(item_key) or projected_name or item_key or iid
        is_equipment = str(it.get("type") or "") == "equipment"
        salvage_token = ""
        salvage_yield = 0
        if is_equipment and iid not in equipped_ids:
            try:
                from game.gear.gear_law import (
                    classify_gear_item,
                    hero_salvage_yield_token,
                    hero_salvage_yield_amount,
                    load_gear_law_contract,
                    validate_hero_rarity,
                )
                law = load_gear_law_contract(repo_root=repo_root)
                key = str(it.get("key") or "").strip()
                cls = classify_gear_item(key=key, item_doc=it, repo_root=repo_root, law=law)
                if str(cls.get("item_class") or "") == "HERO_GEAR":
                    rarity = str(it.get("rarity") or cls.get("rarity") or "").strip()
                    if rarity and validate_hero_rarity(rarity=rarity, law=law):
                        salvage_token = str(hero_salvage_yield_token(rarity=rarity, law=law) or "")
                        salvage_yield = int(hero_salvage_yield_amount(rarity=rarity, law=law) or 0)
            except (AssertionError, ImportError, ValueError, TypeError):
                salvage_token = ""
                salvage_yield = 0
        rng_stats = it.get("rng_stats") if isinstance(it.get("rng_stats"), dict) else {}
        return {
            "id": iid,
            "name": projected_name,
            "type": str(it.get("type") or ""),
            "slot": str(it.get("slot") or ""),
            "rarity": str(it.get("rarity") or "common"),
            "affix": it.get("affix"),
            "damage_bonus_pct": int(item_damage_bonus_pct(it, affixes, player_id=pid)),
            "rng_stats": dict(rng_stats),
            "equipped": iid in equipped_ids,
            "can_salvage": bool(is_equipment and iid not in equipped_ids and salvage_token and salvage_yield > 0),
            "salvage_token": salvage_token,
            "salvage_yield": int(salvage_yield),
        }

    equipped_out: Dict[str, Any] = {}
    by_id = {str(it.get("item_id") or ""): it for it in owned}
    for slot in HERO_GEAR_SLOTS:
        iid = eq_map.get(slot)
        if not iid:
            continue
        found = by_id.get(str(iid))
        if isinstance(found, dict):
            equipped_out[slot] = {**_entry(found)}
        else:
            equipped_out[slot] = {"id": str(iid), "name": str(iid),
                                  "damage_bonus_pct": 0, "equipped": True,
                                  "can_salvage": False}

    stash_out = [_entry(it) for it in owned[:int(stash_limit)]]
    return {"schema": str(doc.get("schema") or "inventory_v0"),
            "equipped": equipped_out, "stash": stash_out}


def combat_projection(*, workdir: str, player_id: str, repo_root: Path) -> Dict[str, Any]:
    """Mirror of the bonus dungeon raids apply: {damage_bonus_pct, items}."""
    doc = _inv_doc(Path(workdir))
    summary = equipped_damage_summary(inv_doc=doc, player_id=str(player_id),
                                      repo_root=repo_root)
    return {
        "damage_bonus_pct": int(summary.get("damage_bonus_pct") or 0),
        "items": list(summary.get("items") or []),
    }


def crafting_projection(*, workdir: str, player_id: str, repo_root: Path) -> Dict[str, Any]:
    """Gear-Law-derived shard wallet + craft recipes for the UI."""
    wd = Path(workdir)
    out: Dict[str, Any] = {"shards": {}, "recipes": []}
    try:
        from game.gear.gear_law import (
            load_gear_law_contract,
            hero_salvage_yield_token,
            hero_shard_recipe_required,
            validate_hero_rarity,
        )
        law = load_gear_law_contract(repo_root=repo_root)
    except (AssertionError, ImportError):
        return out

    heroes = _read_json(wd / "heroes.json", {})
    shards: Dict[str, int] = {}
    for it in (heroes.get("items") or []) if isinstance(heroes, dict) else []:
        if isinstance(it, dict) and str(it.get("owner_id") or "") == str(player_id):
            rs = it.get("rarity_shards") if isinstance(it.get("rarity_shards"), dict) else {}
            for k in sorted(rs.keys(), key=str):
                try:
                    shards[str(k)] = int(rs.get(k) or 0)
                except (ValueError, TypeError):
                    shards[str(k)] = 0
            break
    out["shards"] = shards

    gear = _read_json(repo_root / "game" / "content" / "gear_v1.json", {})
    temps = gear.get("gear_templates") if isinstance(gear, dict) else []
    rarities_with_templates = {str(g.get("rarity") or "") for g in temps if isinstance(g, dict)}

    hero_rules = law.get("hero_gear_rules") if isinstance(law, dict) else {}
    rarity_order = hero_rules.get("rarity_order") if isinstance(hero_rules, dict) else []
    for rarity in rarity_order if isinstance(rarity_order, list) else []:
        r = str(rarity)
        try:
            if not validate_hero_rarity(rarity=r, law=law):
                continue
            token = str(hero_salvage_yield_token(rarity=r, law=law) or "")
            need = int(hero_shard_recipe_required(law=law, token=token) or 0)
        except (AssertionError, ValueError, TypeError):
            continue
        if not token or need <= 0 or r not in rarities_with_templates:
            continue
        have = int(shards.get(token, 0) or 0)
        out["recipes"].append({
            "rarity": r,
            "token": token,
            "need": need,
            "have": have,
            "craftable": bool(have >= need),
        })
    return out
