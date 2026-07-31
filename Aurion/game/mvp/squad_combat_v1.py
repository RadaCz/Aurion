"""Squad combat truth v1 (D3) — ONE formula for preview and battle.

battle_v1 derived unit battle stats and stack normalization inline; the D3
squad-workshop preview must show exactly what the battle will use, so both now
call this module. Pure functions, integer math, deterministic iteration.

- load_units_data(repo_root): units_v1.json contract (fail-closed to {}).
- unit_battle_stats(units_data): hp/atk/def per unit id — the EXACT battle
  derivation (atk=(attack_milli+500)//1000, def likewise, hp=10) layered over
  the legacy militia/archer/scout base stats.
- normalize_stack(troops, militia_gear, units_data): unit_id counts — the
  EXACT battle stack merge (militia_gear kits become their units_v1 units).
- compute_squad_combat_snapshot(...): unit counts + base attack/defense
  (troops-only) + gear attack/defense delta (militia_gear contribution) +
  final totals + contributing gear identities. Preview == battle by
  construction because battle sums the same stats over the same stack.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

# Legacy base units (battle_v1 fallback stats — byte-identical values).
# Fail-closed FALLBACK only (content file missing/corrupt). The single source of
# truth is game/content/units/units_v1.json — militia/archer/scout are declared
# there since 2026-07-20 (P9 scale unification) and MUST stay byte-identical to
# these values; test_contract_unit_stats_single_source_v1 pins both directions.
BASE_UNIT_STATS: Dict[str, Dict[str, int]] = {
    "militia": {"hp": 10, "atk": 2, "def": 1},
    "archer": {"hp": 8, "atk": 2, "def": 1},   # Phase 2 v4 (2026-07-31, owner): archer levelled to matched tier-1 budget of 3000 (2000/1000); the counter-toggle probe proved the earlier 3000/1000 broke the RPS system via raw-stat dominance.
    "scout": {"hp": 6, "atk": 1, "def": 1},
}


def load_units_data(repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """units_v1.json units map; fail-closed to {} on any contract mismatch."""
    root = repo_root or Path(__file__).resolve().parents[2]
    p = root / "game" / "content" / "units" / "units_v1.json"
    if not p.exists():
        return {}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return {}
    if not isinstance(doc, dict) or doc.get("schema") != "units_v1":
        return {}
    units = doc.get("units")
    return units if isinstance(units, dict) else {}


def unit_battle_stats(units_data: Dict[str, Any]) -> Dict[str, Dict[str, int]]:
    """hp/atk/def per unit id — the exact inline derivation battle_v1 used."""
    stats: Dict[str, Dict[str, int]] = {k: dict(v) for k, v in BASE_UNIT_STATS.items()}
    for unit_id, unit_data in sorted((units_data or {}).items()):
        if isinstance(unit_data, dict):
            base_stats = unit_data.get("base_stats_milli", {})
            atk_milli = int(base_stats.get("attack", 1000) or 1000)
            def_milli = int(base_stats.get("defense", 1000) or 1000)
            try:
                _hp = int(unit_data.get("hp") or 10)
            except (TypeError, ValueError):
                _hp = 10
            stats[str(unit_id)] = {
                "hp": _hp,
                "atk": (atk_milli + 500) // 1000,
                "def": (def_milli + 500) // 1000,
            }
    return stats


def unit_battle_stats_milli(units_data: Dict[str, Any]) -> Dict[str, Dict[str, int]]:
    """hp/atk/def per unit id in MILLI — the authored resolution, not rounded.

    Owner decision 2026-07-20 (P9): battle math runs in milli, the fixed-point
    currency the engine already uses everywhere else (loot multipliers, basis
    points). The integer variant above collapsed the content family's 5-15%
    tier steps to one point (spear t1 900 -> 1, t2 1050 -> 1, t3 1250 -> 1);
    this variant keeps them. Same keys as unit_battle_stats so battle code is
    source-agnostic; only magnitudes differ (x1000).
    """
    stats: Dict[str, Dict[str, int]] = {
        k: {"hp": int(v.get("hp", 10)) * 1000,
            "atk": int(v.get("atk", 1)) * 1000,
            "def": int(v.get("def", 1)) * 1000}
        for k, v in BASE_UNIT_STATS.items()
    }
    for unit_id, unit_data in sorted((units_data or {}).items()):
        if isinstance(unit_data, dict):
            base_stats = unit_data.get("base_stats_milli", {})
            try:
                _hp = int(unit_data.get("hp") or 10)
            except (TypeError, ValueError):
                _hp = 10
            stats[str(unit_id)] = {
                "hp": _hp * 1000,
                "atk": int(base_stats.get("attack", 1000) or 1000),
                "def": int(base_stats.get("defense", 1000) or 1000),
            }
    return stats


def normalize_stack(troops: Optional[Dict[str, Any]],
                    militia_gear: Optional[Dict[str, Any]],
                    units_data: Dict[str, Any]) -> Dict[str, int]:
    """unit_id counts — the exact inline merge battle_v1 used."""
    out: Dict[str, int] = {}
    for uk in ("militia", "archer", "scout"):
        try:
            c = int((troops or {}).get(uk, 0) or 0)
        except (ValueError, TypeError):
            c = 0
        if c > 0:
            out[uk] = c
    if militia_gear and isinstance(militia_gear, dict):
        for unitgear_id, count in sorted(militia_gear.items(), key=lambda kv: str(kv[0])):
            if not isinstance(unitgear_id, str) or not isinstance(count, int) or count <= 0:
                continue
            for unit_id, unit_data in sorted((units_data or {}).items()):
                if isinstance(unit_data, dict) and str(unit_data.get("unitgear_id", "")) == unitgear_id:
                    out[str(unit_id)] = int(out.get(str(unit_id), 0) or 0) + int(count)
                    break
    return out


def _totals(stack: Dict[str, int], stats: Dict[str, Dict[str, int]]) -> Dict[str, int]:
    atk = 0
    dfn = 0
    for unit_id in sorted(stack.keys()):
        n = int(stack.get(unit_id, 0) or 0)
        s = stats.get(unit_id) or {"atk": 0, "def": 0}
        atk += n * int(s.get("atk", 0) or 0)
        dfn += n * int(s.get("def", 0) or 0)
    return {"attack": atk, "defense": dfn}


def compute_squad_combat_snapshot(*, troops: Optional[Dict[str, Any]],
                                  militia_gear: Optional[Dict[str, Any]],
                                  units_data: Optional[Dict[str, Any]] = None,
                                  repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """Authoritative squad snapshot shared by preview AND battle reporting.

    base   = troops only (no gear)  — what the squad is worth un-equipped,
    gear   = militia_gear kit units — the equipment contribution,
    final  = base + gear            — exactly the totals battle sums over the
                                      same normalized stack and same stats.
    """
    ud = units_data if units_data is not None else load_units_data(repo_root)
    stats = unit_battle_stats(ud)
    base_stack = normalize_stack(troops, None, ud)
    full_stack = normalize_stack(troops, militia_gear, ud)
    base = _totals(base_stack, stats)
    final = _totals(full_stack, stats)

    gear_items: List[Dict[str, Any]] = []
    for unitgear_id in sorted((militia_gear or {}).keys(), key=str):
        count = (militia_gear or {}).get(unitgear_id)
        if not isinstance(unitgear_id, str) or not isinstance(count, int) or count <= 0:
            continue
        for unit_id, unit_data in sorted((ud or {}).items()):
            if isinstance(unit_data, dict) and str(unit_data.get("unitgear_id", "")) == unitgear_id:
                s = stats.get(str(unit_id)) or {}
                gear_items.append({
                    "unitgear_id": unitgear_id,
                    "unit_id": str(unit_id),
                    "role": str(unit_data.get("role") or ""),
                    "count": int(count),
                    "attack": int(count) * int(s.get("atk", 0) or 0),
                    "defense": int(count) * int(s.get("def", 0) or 0),
                })
                break

    return {
        "schema": "squad_combat_snapshot_v1",
        "unit_counts": full_stack,
        "base": base,
        "gear_delta": {
            "attack": int(final["attack"] - base["attack"]),
            "defense": int(final["defense"] - base["defense"]),
        },
        "final": final,
        "power": int(final["attack"] + final["defense"]),
        "gear_items": gear_items,
        "source": "server",
    }
