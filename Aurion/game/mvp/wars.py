"""War system (Sprint F) - minimal, deterministic, file-based.

State file (workdir):
  - wars.json with schema wars_v1

Supported commands:
  - WAR_DECLARE    payload: {"defender_id": str, "goal": str}
  - WAR_ACCEPT     payload: {"war_id": str}
  - WAR_SURRENDER  payload: {"war_id": str}

Determinism rules:
  - IDs are derived from (attacker_id, defender_id, declared_tick).
  - All maps are stored with sorted keys by the caller's canonical_dumps.
  - Rejects are explicit with reason codes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


ALLOWED_GOALS = ("raid_tribute", "capture_tile", "conquer_village", "break_wall")


@dataclass(frozen=True)
class WarApplyResult:
    ok: bool
    reason: str
    wars: Dict[str, Any]
    war_id: Optional[str]


def empty_wars() -> Dict[str, Any]:
    return {"schema": "wars_v1", "schema_version": 1, "wars": {}}


def normalize_wars(doc: Any) -> Dict[str, Any]:
    if not isinstance(doc, dict):
        return empty_wars()
    wars = doc.get("wars")
    if not isinstance(wars, dict):
        wars = {}
    return {"schema": "wars_v1", "schema_version": int(doc.get("schema_version", 1) or 1), "wars": wars}


def _war_id(attacker_id: str, defender_id: str, declared_tick: int) -> str:
    # Deterministic and readable.
    return f"war_{attacker_id}_{defender_id}_{int(declared_tick)}"


def _get_war(doc: Dict[str, Any], war_id: str) -> Optional[Dict[str, Any]]:
    wars = doc.get("wars")
    if not isinstance(wars, dict):
        return None
    w = wars.get(war_id)
    return w if isinstance(w, dict) else None


def apply_war_declare(
    wars_doc: Dict[str, Any],
    *,
    tick: int,
    attacker_id: str,
    defender_id: str,
    goal: str,
) -> WarApplyResult:
    wars_doc_n = normalize_wars(wars_doc)
    if not attacker_id or not defender_id:
        return WarApplyResult(False, "bad_participants", wars_doc_n, None)
    if attacker_id == defender_id:
        return WarApplyResult(False, "self_war", wars_doc_n, None)
    if goal not in ALLOWED_GOALS:
        return WarApplyResult(False, "bad_goal", wars_doc_n, None)

    war_id = _war_id(attacker_id, defender_id, int(tick))
    wars_map = wars_doc_n["wars"]
    if war_id in wars_map:
        return WarApplyResult(False, "war_already_exists", wars_doc_n, war_id)

    # Prevent multiple concurrent wars between same pair (either direction).
    for wid, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        if str(w.get("status")) in ("declared", "active"):
            a = str(w.get("attacker_id"))
            d = str(w.get("defender_id"))
            if {a, d} == {attacker_id, defender_id}:
                return WarApplyResult(False, "pair_already_at_war", wars_doc_n, str(wid))

    wars_map[war_id] = {
        "war_id": war_id,
        "attacker_id": attacker_id,
        "defender_id": defender_id,
        "goal": goal,
        "status": "declared",
        "declared_tick": int(tick),
        "active_tick": None,
        "ended_tick": None,
        "winner_id": None,
        "end_reason": None,
        "score_by_side": {"attacker": 0, "defender": 0},
        "battles_total": 0,
        "last_battle_tick": None,
        "last_battle_losses_total": 0,
    }
    return WarApplyResult(True, "ok", wars_doc_n, war_id)


def apply_war_accept(wars_doc: Dict[str, Any], *, tick: int, player_id: str, war_id: str) -> WarApplyResult:
    wars_doc_n = normalize_wars(wars_doc)
    w = _get_war(wars_doc_n, war_id)
    if w is None:
        return WarApplyResult(False, "war_not_found", wars_doc_n, war_id)
    if str(w.get("status")) != "declared":
        return WarApplyResult(False, "war_not_declared", wars_doc_n, war_id)
    if str(w.get("defender_id")) != str(player_id):
        return WarApplyResult(False, "only_defender_can_accept", wars_doc_n, war_id)
    w["status"] = "active"
    w["active_tick"] = int(tick)
    return WarApplyResult(True, "ok", wars_doc_n, war_id)


def apply_war_surrender(wars_doc: Dict[str, Any], *, tick: int, player_id: str, war_id: str) -> WarApplyResult:
    wars_doc_n = normalize_wars(wars_doc)
    w = _get_war(wars_doc_n, war_id)
    if w is None:
        return WarApplyResult(False, "war_not_found", wars_doc_n, war_id)
    if str(w.get("status")) not in ("declared", "active"):
        return WarApplyResult(False, "war_not_active", wars_doc_n, war_id)

    attacker_id = str(w.get("attacker_id"))
    defender_id = str(w.get("defender_id"))
    if str(player_id) not in (attacker_id, defender_id):
        return WarApplyResult(False, "not_participant", wars_doc_n, war_id)

    winner_id = defender_id if str(player_id) == attacker_id else attacker_id
    w["status"] = "ended"
    w["ended_tick"] = int(tick)
    w["winner_id"] = winner_id
    w["end_reason"] = "surrender"
    return WarApplyResult(True, "ok", wars_doc_n, war_id)


def list_active_wars_for_player(wars_doc: Dict[str, Any], player_id: str) -> List[Dict[str, Any]]:
    wars_doc_n = normalize_wars(wars_doc)
    out: List[Dict[str, Any]] = []
    wars_map = wars_doc_n.get("wars")
    if not isinstance(wars_map, dict):
        return out
    for _, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        if str(w.get("status")) not in ("declared", "active"):
            continue
        if str(w.get("attacker_id")) == str(player_id) or str(w.get("defender_id")) == str(player_id):
            out.append(w)
    return out


# --- Sprint F MAX v1 helpers (caller-gated; no side-effects outside wars.json) ---


def apply_war_record_battle(
    wars_doc: Dict[str, Any],
    *,
    tick: int,
    attacker_id: str,
    defender_id: str,
    winner_side: str,
    losses_total: int,
) -> WarApplyResult:
    """Record a resolved battle into an active war if one exists.

    winner_side: "attacker" | "defender"

    Determinism: selects the first matching active war by sorted war_id.
    """
    wars_doc_n = normalize_wars(wars_doc)
    wars_map = wars_doc_n.get("wars")
    if not isinstance(wars_map, dict):
        return WarApplyResult(False, "wars_not_map", wars_doc_n, None)

    if not attacker_id or not defender_id or attacker_id == defender_id:
        return WarApplyResult(False, "bad_participants", wars_doc_n, None)
    if winner_side not in ("attacker", "defender"):
        return WarApplyResult(False, "bad_winner_side", wars_doc_n, None)

    found_id: Optional[str] = None
    found_w: Optional[Dict[str, Any]] = None
    flip = False

    for wid, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        if str(w.get("status")) != "active":
            continue
        a = str(w.get("attacker_id"))
        d = str(w.get("defender_id"))
        if a == attacker_id and d == defender_id:
            found_id = str(wid)
            found_w = w
            flip = False
            break
        if a == defender_id and d == attacker_id:
            found_id = str(wid)
            found_w = w
            flip = True
            break

    if found_id is None or found_w is None:
        return WarApplyResult(False, "no_active_war", wars_doc_n, None)

    if flip:
        winner_side = "defender" if winner_side == "attacker" else "attacker"

    sb = found_w.get("score_by_side")
    if not isinstance(sb, dict):
        sb = {"attacker": 0, "defender": 0}
    sb["attacker"] = int(sb.get("attacker") or 0)
    sb["defender"] = int(sb.get("defender") or 0)
    sb[winner_side] = int(sb.get(winner_side) or 0) + 1
    found_w["score_by_side"] = sb

    found_w["battles_total"] = int(found_w.get("battles_total") or 0) + 1
    found_w["last_battle_tick"] = int(tick)
    found_w["last_battle_losses_total"] = int(losses_total)

    return WarApplyResult(True, "ok", wars_doc_n, found_id)


def apply_war_record_raid(
    wars_doc: Dict[str, Any],
    *,
    tick: int,
    attacker_id: str,
    defender_id: str,
    success: bool,
    loot_total: int,
) -> WarApplyResult:
    """Record a raid into an active raid_tribute war if one exists.

    Determinism: selects the first matching active war by sorted war_id.

    - On success, increments score_by_side for the attacker side of the war doc.
    - Always increments raids_total.
    """
    wars_doc_n = normalize_wars(wars_doc)
    wars_map = wars_doc_n.get("wars")
    if not isinstance(wars_map, dict):
        return WarApplyResult(False, "wars_not_map", wars_doc_n, None)

    if not attacker_id or not defender_id or attacker_id == defender_id:
        return WarApplyResult(False, "bad_participants", wars_doc_n, None)

    wid, w, flip = find_active_war_with_goal(
        wars_doc_n, attacker_id=str(attacker_id), defender_id=str(defender_id), goal="raid_tribute"
    )
    if wid is None or w is None:
        return WarApplyResult(False, "no_active_raid_tribute_war", wars_doc_n, None)

    # Determine which side in the war doc corresponds to the caller attacker.
    side = "defender" if bool(flip) else "attacker"

    w["raids_total"] = int(w.get("raids_total") or 0) + 1
    w["last_raid_tick"] = int(tick)
    w["last_raid_loot_total"] = int(loot_total)

    if bool(success):
        sb = w.get("score_by_side")
        if not isinstance(sb, dict):
            sb = {"attacker": 0, "defender": 0}
            w["score_by_side"] = sb
        sb["attacker"] = int(sb.get("attacker") or 0)
        sb["defender"] = int(sb.get("defender") or 0)
        sb[side] = int(sb.get(side) or 0) + 1

    return WarApplyResult(True, "ok", wars_doc_n, str(wid))


def find_active_war_with_goal(
    wars_doc: Dict[str, Any], *, attacker_id: str, defender_id: str, goal: str
) -> Tuple[Optional[str], Optional[Dict[str, Any]], bool]:
    """Find an active war between attacker and defender with the requested goal.

    Returns (war_id, war_dict, flip)
      - flip == False means war.attacker_id==attacker_id and war.defender_id==defender_id
      - flip == True means war.attacker_id==defender_id and war.defender_id==attacker_id

    Determinism: returns the first matching active war by sorted war_id.
    """
    wars_doc_n = normalize_wars(wars_doc)
    wars_map = wars_doc_n.get("wars")
    if not isinstance(wars_map, dict):
        return (None, None, False)
    for wid, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        if str(w.get("status")) != "active":
            continue
        if str(w.get("goal")) != str(goal):
            continue
        a = str(w.get("attacker_id"))
        d = str(w.get("defender_id"))
        if a == attacker_id and d == defender_id:
            return (str(wid), w, False)
        if a == defender_id and d == attacker_id:
            return (str(wid), w, True)
    return (None, None, False)


def apply_war_record_capture_tile(
    wars_doc: Dict[str, Any], *, tick: int, attacker_id: str, defender_id: str
) -> WarApplyResult:
    """Record a successful tile capture into an active capture_tile war.

    Determinism: selects the first matching active war by sorted war_id.
    """
    wars_doc_n = normalize_wars(wars_doc)
    wid, w, flip = find_active_war_with_goal(wars_doc_n, attacker_id=attacker_id, defender_id=defender_id, goal="capture_tile")
    if wid is None or w is None:
        return WarApplyResult(False, "no_active_capture_tile_war", wars_doc_n, None)

    # Score always increments toward the "attacker" side of the war doc.
    # If flip, the caller's attacker_id is the defender side in the war doc.
    side = "defender" if flip else "attacker"
    sb = w.get("score_by_side")
    if not isinstance(sb, dict):
        sb = {"attacker": 0, "defender": 0}
        w["score_by_side"] = sb
    sb["attacker"] = int(sb.get("attacker") or 0)
    sb["defender"] = int(sb.get("defender") or 0)
    sb[side] = int(sb.get(side) or 0) + 1

    w["last_capture_tick"] = int(tick)
    w["captures_total"] = int(w.get("captures_total") or 0) + 1
    return WarApplyResult(True, "ok", wars_doc_n, str(wid))


def apply_war_record_break_wall(
    wars_doc: Dict[str, Any], *, tick: int, attacker_id: str, defender_id: str, wall_damage: int
) -> WarApplyResult:
    """Record a successful wall-damage step into an active break_wall war.

    Determinism: selects the first matching active war by sorted war_id.
    """
    wars_doc_n = normalize_wars(wars_doc)
    wid, w, flip = find_active_war_with_goal(wars_doc_n, attacker_id=attacker_id, defender_id=defender_id, goal="break_wall")
    if wid is None or w is None:
        return WarApplyResult(False, "no_active_break_wall_war", wars_doc_n, None)

    dmg = int(wall_damage)
    if dmg <= 0:
        dmg = 1

    side = "defender" if flip else "attacker"
    sb = w.get("score_by_side")
    if not isinstance(sb, dict):
        sb = {"attacker": 0, "defender": 0}
        w["score_by_side"] = sb
    sb["attacker"] = int(sb.get("attacker") or 0)
    sb["defender"] = int(sb.get("defender") or 0)

    # Wall damage is higher-value than a single capture.
    sb[side] = int(sb.get(side) or 0) + (int(dmg) * 10)

    w["last_break_wall_tick"] = int(tick)
    w["wall_breaks_total"] = int(w.get("wall_breaks_total") or 0) + 1
    w["last_wall_damage"] = int(dmg)
    return WarApplyResult(True, "ok", wars_doc_n, str(wid))



def apply_war_record_conquer_village(
    wars_doc: Dict[str, Any], *, tick: int, attacker_id: str, defender_id: str
) -> WarApplyResult:
    """Record a successful village conquest into an active conquer_village war.

    Determinism: selects the first matching active war by sorted war_id.
    """
    wars_doc_n = normalize_wars(wars_doc)
    wid, w, flip = find_active_war_with_goal(
        wars_doc_n, attacker_id=attacker_id, defender_id=defender_id, goal="conquer_village"
    )
    if wid is None or w is None:
        return WarApplyResult(False, "no_active_conquer_village_war", wars_doc_n, None)

    side = "defender" if flip else "attacker"
    sb = w.get("score_by_side")
    if not isinstance(sb, dict):
        sb = {"attacker": 0, "defender": 0}
        w["score_by_side"] = sb
    sb["attacker"] = int(sb.get("attacker") or 0)
    sb["defender"] = int(sb.get("defender") or 0)
    sb[side] = int(sb.get(side) or 0) + 1

    w["last_conquer_tick"] = int(tick)
    w["conquests_total"] = int(w.get("conquests_total") or 0) + 1
    return WarApplyResult(True, "ok", wars_doc_n, str(wid))


def apply_war_tick_expiry(
    wars_doc: Dict[str, Any],
    *,
    tick: int,
    declare_timeout_ticks: int,
    max_duration_ticks: int,
) -> Tuple[Dict[str, Any], int]:
    """Expire wars deterministically.

    - declared: if tick >= declared_tick + declare_timeout_ticks
    - active: if tick >= active_tick + max_duration_ticks

    Returns: (updated_doc, ended_count)
    """
    wars_doc_n = normalize_wars(wars_doc)
    wars_map = wars_doc_n.get("wars")
    if not isinstance(wars_map, dict):
        return wars_doc_n, 0

    ended = 0
    for _, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        st = str(w.get("status"))
        if st == "declared" and int(declare_timeout_ticks) > 0:
            dt = int(w.get("declared_tick") or 0)
            if dt and int(tick) >= dt + int(declare_timeout_ticks):
                w["status"] = "ended"
                w["ended_tick"] = int(tick)
                w["winner_id"] = None
                w["end_reason"] = "declare_timeout"
                ended += 1
        if st == "active" and int(max_duration_ticks) > 0:
            at = w.get("active_tick")
            if at is not None:
                at_i = int(at)
                if at_i and int(tick) >= at_i + int(max_duration_ticks):
                    w["status"] = "ended"
                    w["ended_tick"] = int(tick)
                    w["winner_id"] = None
                    w["end_reason"] = "max_duration"
                    ended += 1

    return wars_doc_n, int(ended)


def is_pvp_attack_allowed(wars_doc: Dict[str, Any], *, attacker_id: str, defender_id: str) -> bool:
    """Return True if there is an active war between attacker and defender (either direction)."""
    wars_doc_n = normalize_wars(wars_doc)
    wars_map = wars_doc_n.get("wars")
    if not isinstance(wars_map, dict):
        return False


    for _, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        if str(w.get("status")) != "active":
            continue
        a = str(w.get("attacker_id"))
        d = str(w.get("defender_id"))
        if a == str(attacker_id) and d == str(defender_id):
            return True
        if a == str(defender_id) and d == str(attacker_id):
            return True
    return False




def find_active_war_id_between(wars_doc: Dict[str, Any], *, a_id: str, b_id: str) -> str | None:
    """Return an active war_id between two players (either direction), else None.

    Deterministic: iterates wars in sorted order of war_id.
    """
    wars_doc_n = normalize_wars(wars_doc)
    wars_map = wars_doc_n.get("wars")
    if not isinstance(wars_map, dict):
        return None
    a = str(a_id)
    b = str(b_id)
    for war_id, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        if str(w.get("status")) != "active":
            continue
        wa = str(w.get("attacker_id"))
        wd = str(w.get("defender_id"))
        if wa == a and wd == b:
            return str(war_id)
        if wa == b and wd == a:
            return str(war_id)
    return None
