"""D2: hero gear economy crash-recovery helpers (salvage + craft).

Uses heroes.json tx maps (salvage_results, shard_recipe_results) plus
salvage_pending / craft_pending checkpoints so a retry after a partial
write converges without duplicate burn/mint.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


def _pending_map(hero: Dict[str, Any], key: str) -> Dict[str, Any]:
    m = hero.get(key)
    if not isinstance(m, dict):
        m = {}
        hero[key] = m
    return m


def salvage_pending_get(hero: Dict[str, Any], txid: str) -> Optional[Dict[str, Any]]:
    m = hero.get("salvage_pending")
    if not isinstance(m, dict):
        return None
    p = m.get(str(txid))
    return p if isinstance(p, dict) else None


def salvage_pending_set(hero: Dict[str, Any], txid: str, payload: Dict[str, Any]) -> None:
    m = _pending_map(hero, "salvage_pending")
    m[str(txid)] = dict(payload)


def salvage_pending_clear(hero: Dict[str, Any], txid: str) -> None:
    m = hero.get("salvage_pending")
    if isinstance(m, dict) and str(txid) in m:
        del m[str(txid)]


def craft_pending_get(hero: Dict[str, Any], txid: str) -> Optional[Dict[str, Any]]:
    m = hero.get("craft_pending")
    if not isinstance(m, dict):
        return None
    p = m.get(str(txid))
    return p if isinstance(p, dict) else None


def craft_pending_set(hero: Dict[str, Any], txid: str, payload: Dict[str, Any]) -> None:
    m = _pending_map(hero, "craft_pending")
    m[str(txid)] = dict(payload)


def craft_pending_clear(hero: Dict[str, Any], txid: str) -> None:
    m = hero.get("craft_pending")
    if isinstance(m, dict) and str(txid) in m:
        del m[str(txid)]


def item_identity_fingerprint(item: Dict[str, Any]) -> str:
    """Stable identity used to reject same-id replacement during recovery."""
    identity = {
        "item_id": str(item.get("item_id") or ""),
        "type": str(item.get("type") or ""),
        "key": str(item.get("key") or ""),
        "slot": str(item.get("slot") or ""),
        "rarity": str(item.get("rarity") or ""),
        "affix": str(item.get("affix") or ""),
        "owner_id": str(item.get("owner_id") or ""),
        "rng_stats_hash": str(item.get("rng_stats_hash") or ""),
    }
    return hashlib.sha256(canonical_dumps(identity).encode("utf-8")).hexdigest()
