"""Hero gear equipped-state authority v1 (D2).

Single canonical authority for WHICH hero-gear item each player has equipped.

- Store: inventory.json `equipped_by_player: {player_id: {slot: item_id}}`.
- Slots: head / body / weapon (the canonical HERO_GEAR slots).
- The pre-D2 store was ONE global `equipped: {slot: item_id}` map shared by the
  whole world — player B could clobber or read player A's loadout. That legacy
  map is migrated exactly once by attributing every referenced item to its
  `owner_id` (entries whose item no longer exists or has no owner are dropped),
  then removed, so two truths never coexist.

Every reader and writer of equipped state must go through this module:
tick_runner EQUIP_GEAR/UNEQUIP_GEAR + SALVAGE_ITEM equipped-lock,
hero_market listing guard, dungeon_raid (militia_gear fallback + combat
bonus), status projection. heroes.json `hero.equipped` (HERO_EQUIP_ITEM)
is a separate LEGACY alpha surface for heroes.json-inventory items only;
it is not consulted for hero-gear combat, UI or salvage.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

HERO_GEAR_SLOTS = ("head", "body", "weapon")


def _items_by_id(inv_doc: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    items = inv_doc.get("items") if isinstance(inv_doc, dict) else None
    if not isinstance(items, list):
        return out
    for it in items:
        if isinstance(it, dict) and str(it.get("item_id") or ""):
            out[str(it.get("item_id"))] = it
    return out


def migrate_equipped_by_player(inv_doc: Dict[str, Any]) -> bool:
    """One-shot legacy migration: global `equipped` -> `equipped_by_player`.

    Deterministic: each legacy slot reference is attributed to the owner_id of
    the referenced item; references to missing/unowned items are dropped.
    Existing equipped_by_player entries always win (never overwritten).
    Returns True when the document was changed (caller persists it).
    """
    if not isinstance(inv_doc, dict):
        return False
    changed = False
    by_player = inv_doc.get("equipped_by_player")
    if not isinstance(by_player, dict):
        by_player = {}
        inv_doc["equipped_by_player"] = by_player
        changed = True

    legacy = inv_doc.get("equipped")
    if isinstance(legacy, dict) and legacy:
        items = _items_by_id(inv_doc)
        for slot in sorted(legacy.keys(), key=str):
            iid = str(legacy.get(slot) or "")
            if not iid or str(slot) not in HERO_GEAR_SLOTS:
                continue
            it = items.get(iid)
            owner = str(it.get("owner_id") or "") if isinstance(it, dict) else ""
            if not owner:
                continue
            pmap = by_player.get(owner)
            if not isinstance(pmap, dict):
                pmap = {}
                by_player[owner] = pmap
            if str(slot) not in pmap:
                pmap[str(slot)] = iid
        inv_doc["equipped"] = {}
        changed = True
    elif "equipped" in inv_doc and inv_doc.get("equipped") != {}:
        inv_doc["equipped"] = {}
        changed = True
    return changed


def equipped_map(inv_doc: Dict[str, Any], player_id: str) -> Dict[str, str]:
    """Player's {slot: item_id} view (read-only; includes legacy fallback).

    The legacy fallback attributes global-map entries by item ownership so
    un-migrated worlds read correctly before the first gear write.
    """
    out: Dict[str, str] = {}
    if not isinstance(inv_doc, dict):
        return out
    pid = str(player_id)
    by_player = inv_doc.get("equipped_by_player")
    pmap = by_player.get(pid) if isinstance(by_player, dict) else None
    if isinstance(pmap, dict):
        for slot in HERO_GEAR_SLOTS:
            iid = str(pmap.get(slot) or "")
            if iid:
                out[slot] = iid
    legacy = inv_doc.get("equipped")
    if isinstance(legacy, dict) and legacy:
        items = _items_by_id(inv_doc)
        for slot in HERO_GEAR_SLOTS:
            if slot in out:
                continue
            iid = str(legacy.get(slot) or "")
            if not iid:
                continue
            it = items.get(iid)
            if isinstance(it, dict) and str(it.get("owner_id") or "") == pid:
                out[slot] = iid
    return out


def equipped_item_ids(inv_doc: Dict[str, Any], player_id: str) -> List[str]:
    return sorted(equipped_map(inv_doc, player_id).values())


def all_equipped_item_ids(inv_doc: Dict[str, Any]) -> List[str]:
    """Every equipped item id across all players (for global locks)."""
    out: set = set()
    if not isinstance(inv_doc, dict):
        return []
    by_player = inv_doc.get("equipped_by_player")
    if isinstance(by_player, dict):
        for pmap in by_player.values():
            if isinstance(pmap, dict):
                for v in pmap.values():
                    if v is not None and str(v):
                        out.add(str(v))
    legacy = inv_doc.get("equipped")
    if isinstance(legacy, dict):
        for v in legacy.values():
            if v is not None and str(v):
                out.add(str(v))
    return sorted(out)


def set_equipped(inv_doc: Dict[str, Any], player_id: str, slot: str, item_id: str) -> None:
    """Equip item into the player's slot (migrates legacy map first)."""
    migrate_equipped_by_player(inv_doc)
    by_player = inv_doc.setdefault("equipped_by_player", {})
    pmap = by_player.get(str(player_id))
    if not isinstance(pmap, dict):
        pmap = {}
        by_player[str(player_id)] = pmap
    pmap[str(slot)] = str(item_id)


def clear_equipped(inv_doc: Dict[str, Any], player_id: str, slot: str) -> Optional[str]:
    """Unequip the player's slot; returns the removed item_id or None."""
    migrate_equipped_by_player(inv_doc)
    by_player = inv_doc.setdefault("equipped_by_player", {})
    pmap = by_player.get(str(player_id))
    if not isinstance(pmap, dict) or str(slot) not in pmap:
        return None
    return str(pmap.pop(str(slot)))


def equipped_items(inv_doc: Dict[str, Any], player_id: str) -> List[Dict[str, Any]]:
    """Resolved equipped item dicts owned by the player (defensive on owner)."""
    items = _items_by_id(inv_doc)
    eq = equipped_map(inv_doc, player_id)
    out: List[Dict[str, Any]] = []
    for slot in HERO_GEAR_SLOTS:
        iid = eq.get(slot)
        if not iid:
            continue
        it = items.get(iid)
        if isinstance(it, dict) and str(it.get("owner_id") or "") == str(player_id):
            out.append(it)
    return out
