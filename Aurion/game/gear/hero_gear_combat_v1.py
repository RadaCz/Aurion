"""Hero gear combat contribution v1 (D2) — dungeon raids only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from game.gear.hero_gear_state_v1 import equipped_items

DAMAGE_AFFIX = "damage_boost"
# Content cap: sum of equipped damage_boost contract values (whole percent).
MAX_DAMAGE_BONUS_PCT = 50
GEAR_AFFIX_CONTRACT_MISSING = "gear_affix_contract_missing"
GEAR_AFFIX_CONTRACT_INVALID = "gear_affix_contract_invalid"
GEAR_ITEM_AFFIX_MISSING = "gear_item_affix_missing"


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def load_affix_contract(*, repo_root: Path) -> Dict[str, Dict[str, Any]]:
    doc = _read_json(repo_root / "game" / "content" / "gear_v1.json")
    affixes = doc.get("affixes") if isinstance(doc, dict) else None
    if not isinstance(affixes, dict):
        raise AssertionError(GEAR_AFFIX_CONTRACT_MISSING)
    if DAMAGE_AFFIX not in affixes:
        raise AssertionError(GEAR_AFFIX_CONTRACT_MISSING)
    spec = affixes.get(DAMAGE_AFFIX)
    if not isinstance(spec, dict):
        raise AssertionError(GEAR_AFFIX_CONTRACT_INVALID)
    try:
        val = int(spec.get("value") or 0)
    except (ValueError, TypeError) as e:
        raise AssertionError(GEAR_AFFIX_CONTRACT_INVALID) from e
    if val <= 0:
        raise AssertionError(GEAR_AFFIX_CONTRACT_INVALID)
    return affixes


def _is_canonical_hero_gear(item: Dict[str, Any], *, player_id: str) -> bool:
    if str(item.get("type") or "") != "equipment":
        return False
    if str(item.get("owner_id") or "") != str(player_id):
        return False
    src = item.get("source")
    if isinstance(src, dict):
        kind = str(src.get("kind") or "")
        if kind in {"dungeon_clear", "shard_recipe", "hero_market"}:
            return True
    key = str(item.get("key") or "")
    return bool(key and item.get("rarity"))


def item_damage_bonus_pct(
    item: Optional[Dict[str, Any]],
    affixes: Dict[str, Any],
    *,
    player_id: str,
    fail_closed: bool = False,
) -> int:
    if not isinstance(item, dict):
        return 0
    if not _is_canonical_hero_gear(item, player_id=player_id):
        return 0
    affix = str(item.get("affix") or "")
    if not affix:
        if fail_closed and str(item.get("slot") or "") in {"head", "body", "weapon"}:
            raise AssertionError(GEAR_ITEM_AFFIX_MISSING)
        return 0
    if affix != DAMAGE_AFFIX:
        return 0
    spec = affixes.get(DAMAGE_AFFIX) if isinstance(affixes, dict) else None
    if not isinstance(spec, dict):
        raise AssertionError(GEAR_AFFIX_CONTRACT_INVALID)
    try:
        val = int(spec.get("value") or 0)
    except (ValueError, TypeError) as e:
        raise AssertionError(GEAR_AFFIX_CONTRACT_INVALID) from e
    if val <= 0:
        raise AssertionError(GEAR_AFFIX_CONTRACT_INVALID)
    return max(0, val)


def equipped_damage_summary(
    *,
    inv_doc: Dict[str, Any],
    player_id: str,
    repo_root: Path,
    fail_closed: bool = False,
) -> Dict[str, Any]:
    affixes = load_affix_contract(repo_root=repo_root)
    total_pct = 0
    contrib: List[Dict[str, Any]] = []
    for it in equipped_items(inv_doc, str(player_id)):
        pct = item_damage_bonus_pct(it, affixes, player_id=str(player_id), fail_closed=fail_closed)
        if pct <= 0:
            continue
        contrib.append({
            "item_id": str(it.get("item_id") or ""),
            "name": str(it.get("name") or it.get("key") or ""),
            "slot": str(it.get("slot") or ""),
            "affix": DAMAGE_AFFIX,
            "damage_bonus_pct": int(pct),
        })
        total_pct += pct
    capped = total_pct > MAX_DAMAGE_BONUS_PCT
    total_pct = min(int(total_pct), MAX_DAMAGE_BONUS_PCT)
    return {
        "damage_bonus_pct": int(total_pct),
        "mult_milli": 1000 + int(total_pct) * 10,
        "items": contrib,
        "capped": bool(capped),
    }


def dungeon_damage_summary(*, workdir: str, player_id: str, repo_root: Path) -> Dict[str, Any]:
    inv = _read_json(Path(workdir) / "inventory.json")
    if not isinstance(inv, dict):
        inv = {}
    return equipped_damage_summary(
        inv_doc=inv,
        player_id=str(player_id),
        repo_root=repo_root,
        fail_closed=True,
    )


def compose_mult_milli(base: Any, gear_mult_milli: int) -> int:
    if isinstance(base, bool):
        base_milli = 1000
    elif isinstance(base, int):
        base_milli = int(base)
    elif isinstance(base, float):
        base_milli = int(round(base * 1000))
    else:
        try:
            base_milli = int(round(float(base) * 1000))
        except (ValueError, TypeError):
            base_milli = 1000
    return (int(base_milli) * int(gear_mult_milli)) // 1000
