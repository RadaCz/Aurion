"""First-session flow moments (read-only, deterministic).

Maps player history (feed, troops, target deck, quest rail) into emotional beats the UI can
render without inventing mechanics: arrival → scout → raid choice → victory → expansion.

build_session_moment(player_state, events, tick) -> dict  (schema "session_moment_v1")
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

_SCHEMA = "session_moment_v1"
_FLOW_STEPS = ("Scout", "Strike", "Loot", "Grow")
_RAID_READY_MILITIA = 5


def _feed_stats(events: List[Dict[str, Any]]) -> Tuple[int, int, int]:
    scouts = raids_won = raids_total = 0
    for it in events or []:
        if not isinstance(it, dict):
            continue
        kind = str(it.get("kind") or "")
        if kind == "SCOUT_RESULT":
            scouts += 1
        elif kind == "RAID_RESULT":
            raids_total += 1
            co = it.get("combat_outcome") if isinstance(it.get("combat_outcome"), dict) else {}
            if str(co.get("verdict") or "") == "Victory" or str(it.get("status") or "") != "failed":
                raids_won += 1
    return scouts, raids_won, raids_total


def _militia(player_state: Dict[str, Any]) -> int:
    t = player_state.get("troops") if isinstance(player_state.get("troops"), dict) else {}
    try:
        return int(t.get("militia") or 0)
    except (TypeError, ValueError):
        return 0


def _deck_raid_ready(target_deck: List[Dict[str, Any]]) -> bool:
    return any(
        isinstance(t, dict) and t.get("known") and str(t.get("action_kind") or "") == "raid"
        for t in (target_deck or [])
    )


def _deck_scout_pending(target_deck: List[Dict[str, Any]]) -> bool:
    return any(
        isinstance(t, dict) and str(t.get("action_kind") or "") == "scout"
        for t in (target_deck or [])
    )


def _resolve_phase(
    *,
    has_village: bool,
    mil: int,
    scouts: int,
    raids_won: int,
    first_combat_done: bool,
    raid_ready: bool,
    scout_pending: bool,
) -> str:
    if not has_village:
        return "arrival"
    if first_combat_done or raids_won >= 2:
        return "expansion"
    if raids_won >= 1:
        return "first_victory"
    if raid_ready and mil >= _RAID_READY_MILITIA:
        return "first_raid_choice"
    if scout_pending or scouts >= 1 or mil >= 3:
        return "first_scout"
    return "arrival"


def _phase_copy(phase: str, *, mil: int, raid_ready: bool) -> Tuple[str, str]:
    if phase == "arrival":
        return (
            "Command post online",
            "The frontier is restless — build your base and prepare the first strike.",
        )
    if phase == "first_scout":
        return (
            "Send a scout",
            "Learn the target's strength before you march. Scouting reveals loot and risk.",
        )
    if phase == "first_raid_choice":
        return (
            "Target revealed — time to strike",
            "Hold Line protects your army; aggressive pushes hit harder.",
        )
    if phase == "first_victory":
        return (
            "First blood!",
            "Loot is yours — your commander gains XP. Barracks unlock bigger raids on stronger camps.",
        )
    return (
        "Expand your borders",
        f"You have {mil} militia — — stronger camps, dungeons, and crafting await.",
    )


def _ui_mode(phase: str) -> str:
    if phase in ("arrival", "first_scout", "first_raid_choice"):
        return "action_first"
    if phase == "first_victory":
        return "build_allowed"
    return "full"


def _flow_rail(phase: str) -> Dict[str, Any]:
    idx = {"arrival": 0, "first_scout": 0, "first_raid_choice": 1, "first_victory": 2, "expansion": 3}.get(phase, 0)
    completed = max(0, idx - (1 if phase == "first_raid_choice" else 0))
    if phase in ("first_victory", "expansion"):
        completed = max(completed, idx)
    return {
        "steps": list(_FLOW_STEPS),
        "active_index": idx,
        "completed_through": min(idx, completed),
    }


def _depth_tease(
    phase: str,
    *,
    dungeon_suggestion: Optional[Dict[str, Any]],
    near_future_unlocks: List[Dict[str, str]],
) -> Optional[Dict[str, str]]:
    if phase in ("first_scout", "first_raid_choice") and isinstance(dungeon_suggestion, dict):
        dx, dy = dungeon_suggestion.get("x"), dungeon_suggestion.get("y")
        if dx is not None and dy is not None:
            return {
                "id": "dungeon_rumor",
                "label": "🏚️ Ruins nearby",
                "hint": f"After your first victory you unlock dungeon runs ({dx},{dy}).",
            }
    if phase in ("first_victory", "expansion"):
        for u in near_future_unlocks or []:
            if isinstance(u, dict) and str(u.get("id") or "") == "loot_chain":
                return u
        return {
            "id": "loot_chain",
            "label": "🎒 Loot chain",
            "hint": "Raid → shard → salvage → craft → stronger commander.",
        }
    if phase == "arrival":
        return {
            "id": "first_blood_tease",
            "label": "🩸 First blood",
            "hint": "First NPC win = bonus loot + hero XP (after training).",
        }
    return None


def _primary_secondary_actions(
    phase: str,
    available_actions: List[Dict[str, Any]],
) -> Tuple[Optional[str], List[str]]:
    acts = [a for a in (available_actions or []) if isinstance(a, dict)]
    combat_prefix = ("target_", "train_scout", "train_militia", "scout_")
    build_prefix = ("build_",)

    def _pick(prefixes: Tuple[str, ...]) -> Optional[str]:
        for a in acts:
            if a.get("enabled") is False:
                continue
            aid = str(a.get("id") or "")
            if any(aid.startswith(p) for p in prefixes):
                return aid
        return None

    if phase in ("first_scout", "first_raid_choice", "arrival"):
        primary = _pick(combat_prefix) or _pick(("build_",)) or (str(acts[0]["id"]) if acts else None)
        secondary = [
            str(a["id"]) for a in acts
            if str(a.get("id") or "") != primary and a.get("enabled") is not False
        ][:3]
        return primary, secondary

    primary = _pick(("claim_reward",)) or _pick(combat_prefix) or _pick(build_prefix)
    if not primary and acts:
        primary = str(acts[0].get("id") or "")
    secondary = [
        str(a["id"]) for a in acts
        if str(a.get("id") or "") != primary and a.get("enabled") is not False
    ][:3]
    return primary, secondary


def build_session_moment(
    player_state: Dict[str, Any],
    events: List[Dict[str, Any]],
    tick: int,
    *,
    available_actions: Optional[List[Dict[str, Any]]] = None,
    near_future_unlocks: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """Deterministic session beat from player history (read-only)."""
    ps = player_state if isinstance(player_state, dict) else {}
    feed = events if isinstance(events, list) else []
    village = ps.get("village") if isinstance(ps.get("village"), dict) else {}
    has_village = bool(ps.get("village_id") or village.get("id"))
    target_deck = ps.get("target_deck") if isinstance(ps.get("target_deck"), list) else []
    quest_rail = ps.get("quest_rail") if isinstance(ps.get("quest_rail"), dict) else {}
    dungeon_suggestion = ps.get("dungeon_suggestion") if isinstance(ps.get("dungeon_suggestion"), dict) else None
    nfu = near_future_unlocks if isinstance(near_future_unlocks, list) else []

    mil = _militia(ps)
    scouts, raids_won, _ = _feed_stats(feed)
    first_combat_done = bool(quest_rail.get("first_combat_done"))
    raid_ready = _deck_raid_ready(target_deck)
    scout_pending = _deck_scout_pending(target_deck)

    phase = _resolve_phase(
        has_village=has_village,
        mil=mil,
        scouts=scouts,
        raids_won=raids_won,
        first_combat_done=first_combat_done,
        raid_ready=raid_ready,
        scout_pending=scout_pending,
    )
    headline, subhead = _phase_copy(phase, mil=mil, raid_ready=raid_ready)
    headline_key = f"session.{phase}.headline"
    subhead_key = f"session.{phase}.subhead"
    ui_mode = _ui_mode(phase)
    suppress_build = ui_mode == "action_first" and phase != "arrival"
    if phase == "arrival":
        suppress_build = mil >= 3 and scout_pending

    acts = available_actions if isinstance(available_actions, list) else []
    primary_id, secondary_ids = _primary_secondary_actions(phase, acts)

    return {
        "schema": _SCHEMA,
        "tick": int(tick or 0),
        "phase": phase,
        "headline": headline,
        "subhead": subhead,
        "headline_key": headline_key,
        "subhead_key": subhead_key,
        "primary_action": primary_id,
        "secondary_actions": secondary_ids,
        "depth_tease": _depth_tease(phase, dungeon_suggestion=dungeon_suggestion, near_future_unlocks=nfu),
        "ui_mode": ui_mode,
        "flow_rail": _flow_rail(phase),
        "suppress_build_primary": bool(suppress_build),
        "raids_won": raids_won,
        "scouts_sent": scouts,
    }
