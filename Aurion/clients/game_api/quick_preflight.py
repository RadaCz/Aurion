"""Fail-closed preflight for /api/game/quick/{train,scout,raid} (v709 runtime-audit P0).

The v708 runtime audit proved these routes answered 200 for commands the very
next tick rejected (barracks_required / food_deficit / no_scouts /
not_enough_troops) — the player saw click -> success -> a silent rejection in
the feed. Each check below MIRRORS its tick_runner rule (same reason code,
same threshold) so the route can answer 400 immediately without the command
ever entering the queue. tick_runner stays the authority: preflight is a
projection of its rules at command time and must never be stricter (militia
trains without barracks; the food guard only bites when existing upkeep > 0).

Raises WriterError so quick_actions_route's existing rejected-command branch
(400 + last_action_report) handles the response uniformly.
Guarded by tests/test_quick_action_preflight_v1.py.
"""

from __future__ import annotations

from typing import Any, Dict

from game.client_writer import WriterError

# Units a raid commits (mirrors quick_raid._RAID_UNITS; scouts are recon).
_RAID_UNITS = ("militia", "archer")


def _troops(village: Dict[str, Any]) -> Dict[str, Any]:
    t = village.get("troops") if isinstance(village, dict) else None
    return t if isinstance(t, dict) else {}


def _count(troops: Dict[str, Any], unit: str) -> int:
    try:
        return int(troops.get(unit, 0) or 0)
    except (TypeError, ValueError):
        return 0


def preflight_train(village: Dict[str, Any], unit: str) -> None:
    """Mirror of tick_runner TRAIN rejections that depend only on current state."""
    if not isinstance(village, dict):
        return  # unknown village: let the engine emit its own unknown_village reject
    # KROK 46 mirror: barracks required for archer/scout only, never militia.
    buildings = village.get("buildings") if isinstance(village.get("buildings"), dict) else {}
    barracks_lvl = _count(buildings, "barracks")
    if unit in ("archer", "scout") and barracks_lvl < 1:
        raise WriterError("barracks_required", f"{unit} requires barracks level 1")
    # P35.1 mirror: block new training only when existing upkeep > 0 and food <= 0.
    troops = _troops(village)
    upkeep = _count(troops, "militia") * 1 + _count(troops, "archer") * 2 + _count(troops, "scout") * 1
    resources = village.get("resources") if isinstance(village.get("resources"), dict) else {}
    if upkeep > 0 and _count(resources, "food") <= 0:
        raise WriterError("food_deficit", "village is in food deficit — build a Crop Field")


def preflight_scout(village: Dict[str, Any]) -> None:
    """Mirror of tick_runner SCOUT_SEND: an owned village, then >= 1 scout home."""
    if not isinstance(village, dict):
        # Preflight v2: no owned village -> the tick would reject no_village;
        # fail closed at the route instead of queue-then-reject.
        raise WriterError("no_village", "no village yet — found your village first")
    if _count(_troops(village), "scout") < 1:
        raise WriterError("no_scouts", "no scouts at home — train scouts in the Barracks")


def preflight_owned_village(village_id: Any, *, code: str = "missing_village") -> None:
    """Preflight v2: quick actions from a player with no village fail closed
    (same 400 error codes the route used to return, now WITH a last_action_report)."""
    if not village_id:
        raise WriterError(code, "player has no village yet — found your village first")


def preflight_raid(from_village: Dict[str, Any]) -> None:
    """Mirror of tick_runner ATTACK no_troops: an empty garrison cannot raid."""
    if not isinstance(from_village, dict):
        return
    troops = _troops(from_village)
    if all(_count(troops, unit) < 1 for unit in _RAID_UNITS):
        raise WriterError("no_troops", "no troops at home — train militia first")
