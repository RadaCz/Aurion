"""Runtime + content validation for hero gear dungeon drops (fail-closed)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class HeroGearDropContractError(Exception):
    def __init__(self, code: str, *, rarity: str = "", tier: int = 0) -> None:
        super().__init__(code)
        self.code = str(code)
        self.rarity = str(rarity)
        self.tier = int(tier)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None


def _pick_weighted_key(*, weights: Dict[str, Any], roll_int: int) -> str:
    pairs = [(str(k), int(w)) for k, w in sorted(weights.items()) if int(w or 0) > 0]
    total = sum(w for _, w in pairs)
    if total <= 0:
        raise HeroGearDropContractError("gear_drop_table_empty", tier=0)
    pick = int(roll_int) % total
    acc = 0
    for k, w in pairs:
        acc += w
        if pick < acc:
            return k
    raise HeroGearDropContractError("gear_drop_table_pick_failed")


def resolve_hero_gear_drop(
    *,
    repo_root: Path,
    tier: int,
    roll_hex: str,
    gear_templates: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Return chosen template dict or None when rolled rarity has zero weight."""
    gdt_path = repo_root / "game" / "content" / "gear_drop_tables_v1.json"
    gdt = _read_json(gdt_path)
    if not isinstance(gdt, dict):
        raise HeroGearDropContractError("gear_drop_tables_missing", tier=int(tier))
    hero = gdt.get("hero_gear_drops") if isinstance(gdt.get("hero_gear_drops"), dict) else {}
    dtt = hero.get("dungeon_tier_tables") if isinstance(hero.get("dungeon_tier_tables"), dict) else {}
    table = dtt.get(str(int(tier)))
    if not isinstance(table, dict):
        raise HeroGearDropContractError("gear_drop_tier_table_missing", tier=int(tier))
    rw = table.get("rarity_weights") if isinstance(table.get("rarity_weights"), dict) else {}
    roll_int = int(str(roll_hex)[:8], 16)
    rarity = _pick_weighted_key(weights=rw, roll_int=roll_int)
    pool = [
        g for g in gear_templates
        if isinstance(g, dict) and str(g.get("rarity") or "") == str(rarity)
    ]
    if len(pool) == 0:
        if int(rw.get(rarity) or 0) > 0:
            raise HeroGearDropContractError(
                "gear_template_missing_for_rarity",
                rarity=str(rarity),
                tier=int(tier),
            )
        return None
    roll2 = int(str(roll_hex)[8:16], 16) if len(str(roll_hex)) >= 16 else roll_int
    pool_sorted = sorted(pool, key=lambda g: str(g.get("id") or ""))
    return pool_sorted[roll2 % len(pool_sorted)]


def validate_content_hero_gear_drop_tables(*, repo_root: Path) -> List[str]:
    """Return violation codes (empty list == ok). Used by proof tooling."""
    violations: List[str] = []
    gdt = _read_json(repo_root / "game" / "content" / "gear_drop_tables_v1.json")
    gear = _read_json(repo_root / "game" / "content" / "gear_v1.json")
    if not isinstance(gdt, dict) or not isinstance(gear, dict):
        return ["gear_content_missing"]
    temps = gear.get("gear_templates") if isinstance(gear.get("gear_templates"), list) else []
    by_rarity: Dict[str, int] = {}
    for t in temps:
        if isinstance(t, dict):
            by_rarity[str(t.get("rarity") or "")] = by_rarity.get(str(t.get("rarity") or ""), 0) + 1
    hero = gdt.get("hero_gear_drops") if isinstance(gdt.get("hero_gear_drops"), dict) else {}
    dtt = hero.get("dungeon_tier_tables") if isinstance(hero.get("dungeon_tier_tables"), dict) else {}
    for tier_key, table in sorted(dtt.items()):
        if not isinstance(table, dict):
            continue
        rw = table.get("rarity_weights") if isinstance(table.get("rarity_weights"), dict) else {}
        for rarity, wt in sorted(rw.items()):
            if int(wt or 0) > 0 and by_rarity.get(str(rarity), 0) <= 0:
                violations.append(f"gear_template_missing_for_rarity:tier={tier_key}:rarity={rarity}")
    return violations
