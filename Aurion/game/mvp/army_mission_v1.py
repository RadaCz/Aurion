"""Army mission projection v1: one pre-battle decision from existing truth."""

from __future__ import annotations

from typing import Any, Dict, Optional

from game.mvp.squad_combat_v1 import load_units_data, unit_battle_stats


def _count(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _integer(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _target_at(status: Dict[str, Any], x: int, y: int) -> Optional[Dict[str, Any]]:
    for item in status.get("target_deck") or []:
        tile = item.get("tile") if isinstance(item, dict) else None
        if isinstance(tile, dict) and _integer(tile.get("x")) == int(x) and _integer(tile.get("y")) == int(y):
            return item
    return None


def build_army_mission(*, status: Dict[str, Any], x: int, y: int,
                       militia: int, archer: int = 0) -> Dict[str, Any]:
    """Build a deterministic, presentation-ready mission decision.

    The target deck owns intel/risk/reward. Squad gear owns combat values. This
    projection only joins those truths and caps the requested base troops to
    what is actually home.
    """
    home = status.get("troops") if isinstance(status.get("troops"), dict) else {}
    selected = {
        "militia": min(_count(militia), _count(home.get("militia"))),
        "archer": min(_count(archer), _count(home.get("archer"))),
    }
    target = _target_at(status, int(x), int(y))
    squad = ((status.get("squad_gear") or {}).get("squad") or {})
    gear_items = squad.get("gear_items") if isinstance(squad.get("gear_items"), list) else []
    gear_attack = sum(_count(item.get("attack")) for item in gear_items if isinstance(item, dict))
    gear_defense = sum(_count(item.get("defense")) for item in gear_items if isinstance(item, dict))
    # Same source of truth the battle uses (units_v1.json via squad_combat_v1);
    # this screen used to read the hardcoded fallback directly.
    _stats = unit_battle_stats(load_units_data())
    base_attack = sum(selected[unit] * int(_stats.get(unit, {}).get("atk", 0))
                      for unit in ("militia", "archer"))
    base_defense = sum(selected[unit] * int(_stats.get(unit, {}).get("def", 0))
                       for unit in ("militia", "archer"))
    attack = base_attack + gear_attack
    defense = base_defense + gear_defense

    known = bool(target and target.get("known"))
    recommended = _count(((target or {}).get("recommended_troops") or {}).get("militia"))
    action_kind = str((target or {}).get("action_kind") or "scout")
    action_reason = str((target or {}).get("action_reason") or "")
    selected_total = selected["militia"] + selected["archer"]
    if known and action_kind == "scout" and action_reason == "outmatched":
        # The camp is revealed but outmatches the squad: the honest next step is to
        # TRAIN, not to re-scout a tile the player already knows.
        readiness, outcome = "reinforce", "risky"
    elif not target or not known or action_kind == "scout":
        readiness, outcome = "scout", "unknown"
    elif selected_total <= 0:
        readiness, outcome = "empty", "blocked"
    elif recommended and selected["militia"] < recommended:
        readiness, outcome = "reinforce", "risky"
    else:
        readiness = "ready"
        outcome = "favored" if str(target.get("risk_band") or target.get("risk")) == "low" else "contested"

    loot = (target or {}).get("loot_estimate") or (target or {}).get("possible_reward") or {}
    return {
        "schema": "army_mission_v1",
        "target": {
            "x": int(x), "y": int(y),
            "id": str((target or {}).get("id") or ""),
            "known": known,
            "risk": str((target or {}).get("risk_band") or (target or {}).get("risk") or "unknown"),
            "travel_ticks": _count((target or {}).get("travel_ticks")),
            "loot_estimate": loot if isinstance(loot, dict) else {},
            "recommended_militia": recommended,
        },
        "squad": {
            "selected": selected,
            "gear_units": [dict(item) for item in gear_items if isinstance(item, dict)],
            "attack": attack,
            "defense": defense,
            "power": attack + defense,
            "gear_delta": {"attack": gear_attack, "defense": gear_defense},
        },
        "decision": {
            "readiness": readiness,
            "expected_outcome": outcome,
            "primary_action": "raid" if readiness == "ready" else ("scout" if readiness == "scout" else "train"),
        },
    }
