"""C8.1 — single source of truth for defense-decision constants and defense maths.

The PATROL command handler, the battle resolver and the defense projection all read from here so a
value can never be defined twice (e.g. patrol food cost) or drift from the number the battle actually
applies (e.g. the wall defence bonus). Economy costs/durations for wall & training live in
``economy_costs`` / ``unit_economy`` and are NOT duplicated here — this module owns only the small
defense-specific rules.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

# --- PATROL command rules (read by the PATROL handler AND the projection) ---
PATROL_FOOD_COST = 10
PATROL_THREAT_REDUCTION = 15

# --- defense maths shared with the battle resolver ---
# The battle adds this per wall level to the defender's total defence; the projection reports the
# SAME delta so "actual defense delta" is truthful.
#
# Phase 5 VILLAGE (2026-07-30): bumped from 2 to 5. Phase 1 sim proved
# that at +2/level the wall was invisible — tut_walled (wall lv 2)
# showed identical losses to tut_prepared (wall lv 0). The wall must
# be a real defensive investment: at +5/level, wall lv 3 = +15 def
# (equivalent to 15 extra militia defenders), a meaningful trade
# against building priorities. Existing wall tests are relative
# comparisons (wall > no-wall), so they still hold at the higher
# rate.
_WALL_DEF_PER_LEVEL = 5
_UNIT_DEF: Dict[str, int] = {"militia": 1, "archer": 1, "scout": 1}


def patrol_rules() -> Dict[str, int]:
    """The one definition of PATROL cost + effect."""
    return {"food_cost": int(PATROL_FOOD_COST), "threat_reduction": int(PATROL_THREAT_REDUCTION)}


def wall_defense_bonus(wall_level: int) -> int:
    """Defence added by a wall of ``wall_level`` (matches the battle resolver)."""
    try:
        lvl = int(wall_level)
    except (TypeError, ValueError):
        lvl = 0
    return max(0, lvl) * int(_WALL_DEF_PER_LEVEL)


def unit_defense(unit: str) -> int:
    return int(_UNIT_DEF.get(str(unit), 1))


def total_unit_defense(troops: Dict[str, int]) -> int:
    out = 0
    for u, v in (troops or {}).items():
        try:
            n = int(v or 0)
        except (TypeError, ValueError):
            n = 0
        if n:
            out += n * unit_defense(u)
    return out


# --------------------------------------------------------------------------------------------------
# Command-parity validators. These mirror the acceptance rules the production TRAIN / VILLAGE_BUILD_START
# / PATROL command handlers enforce, so the defense projection never advertises an action the command
# would then reject. They are the SAME predicates (not a second economic table — cost/duration still
# come from the real economy) and are locked to the commands by the C8.1 parity tests. Each returns
# None when the command would ACCEPT, else a reason string matching the command's rejection reason.
# --------------------------------------------------------------------------------------------------

DEFAULT_MAX_TRAIN_QUEUE_LEN = 10   # matches rs_params default max_train_queue_len used by TRAIN


def _resources(village: Dict[str, Any]) -> Dict[str, int]:
    r = village.get("resources") if isinstance(village.get("resources"), dict) else {}
    return {k: int(r.get(k) or 0) for k in ("wood", "clay", "iron", "food")}


def _affordable(village: Dict[str, Any], cost: Dict[str, Any]) -> bool:
    res = _resources(village)
    return all(int(res.get(str(k), 0)) >= int(v) for k, v in (cost or {}).items())


def train_disabled_reason(village: Dict[str, Any], *, unit: str, amount: int, cost: Dict[str, Any],
                          max_train_queue_len: int = DEFAULT_MAX_TRAIN_QUEUE_LEN) -> Optional[str]:
    """Acceptance gates of the TRAIN command (KROK 46 barracks unlock + upkeep + queue cap + cost)."""
    if int(amount) <= 0:
        return "invalid_amount"
    if str(unit) not in ("militia", "archer", "scout"):
        return "unknown_unit"
    buildings = village.get("buildings") if isinstance(village.get("buildings"), dict) else {}
    barracks = int(buildings.get("barracks", 0) or 0)
    if str(unit) in ("archer", "scout") and barracks < 1:
        return "barracks_required"
    troops = village.get("troops") if isinstance(village.get("troops"), dict) else {}
    upkeep = (int(troops.get("militia", 0) or 0) * 1 + int(troops.get("archer", 0) or 0) * 2
              + int(troops.get("scout", 0) or 0) * 1)
    if upkeep > 0 and int(_resources(village).get("food", 0)) <= 0:
        return "food_deficit"
    tq = village.get("train_queue")
    if int(max_train_queue_len) > 0 and isinstance(tq, list) and len(tq) >= int(max_train_queue_len):
        return "train_queue_full"
    if not _affordable(village, cost):
        return "insufficient_resources"
    return None


def wall_build_disabled_reason(village: Dict[str, Any], *, cost: Dict[str, Any]) -> Optional[str]:
    """Acceptance gates of VILLAGE_BUILD_START for a wall upgrade (village + affordability). The wall has
    no prerequisite/max-level gate in the current economy; a build queue never blocks (jobs enqueue)."""
    if not isinstance(village, dict) or not village:
        return "unknown_village"
    if not isinstance(cost, dict) or not cost:
        return "unknown_building"
    if not _affordable(village, cost):
        return "insufficient_resources"
    return None


def patrol_disabled_reason(village: Dict[str, Any]) -> Optional[str]:
    """Acceptance gate of the PATROL command: enough food for the patrol's own cost."""
    if int(_resources(village).get("food", 0)) < int(PATROL_FOOD_COST):
        return "patrol_not_enough_food"
    return None
