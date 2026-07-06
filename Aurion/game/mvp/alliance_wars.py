"""Alliance war system (v1) - minimal, deterministic, file-based.

State file (workdir):
  - alliance_wars.json with schema alliance_wars_v1

Participants:
  - attacker_tag: alliance tag (string)
  - defender_tag: alliance tag (string)

Supported commands (applied by tick_runner):
  - ALLIANCE_WAR_DECLARE    payload: {defender_tag: str, goal: str}
  - ALLIANCE_WAR_ACCEPT     payload: {war_id: str}
  - ALLIANCE_WAR_SURRENDER  payload: {war_id: str}

Determinism:
  - war_id is derived from (attacker_tag, defender_tag, declared_tick)
  - selection helpers iterate by sorted war_id
  - no time / randomness
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


ALLOWED_GOALS = (
    "raid_tribute",
    "capture_tile",
    "conquer_village",
    "break_wall",
)


@dataclass(frozen=True)
class AllianceWarApplyResult:
    ok: bool
    reason: str
    wars: Dict[str, Any]
    war_id: Optional[str]


def empty_alliance_wars() -> Dict[str, Any]:
    return {"schema": "alliance_wars_v1", "schema_version": 1, "wars": {}}


def normalize_alliance_wars(doc: Any) -> Dict[str, Any]:
    if not isinstance(doc, dict):
        return empty_alliance_wars()
    wars = doc.get("wars")
    if not isinstance(wars, dict):
        wars = {}
    return {
        "schema": "alliance_wars_v1",
        "schema_version": int(doc.get("schema_version", 1) or 1),
        "wars": wars,
    }


def _war_id(attacker_tag: str, defender_tag: str, declared_tick: int) -> str:
    return f"awar_{attacker_tag}_{defender_tag}_{int(declared_tick)}"


def _get_war(doc: Dict[str, Any], war_id: str) -> Optional[Dict[str, Any]]:
    wars = doc.get("wars")
    if not isinstance(wars, dict):
        return None
    w = wars.get(war_id)
    return w if isinstance(w, dict) else None


def apply_alliance_war_declare(
    wars_doc: Dict[str, Any],
    *,
    tick: int,
    attacker_tag: str,
    defender_tag: str,
    goal: str,
) -> AllianceWarApplyResult:
    wars_doc_n = normalize_alliance_wars(wars_doc)
    a = str(attacker_tag or "").strip()
    d = str(defender_tag or "").strip()
    g = str(goal or "").strip()
    if not a or not d:
        return AllianceWarApplyResult(False, "bad_participants", wars_doc_n, None)
    if a == d:
        return AllianceWarApplyResult(False, "self_war", wars_doc_n, None)
    if g not in ALLOWED_GOALS:
        return AllianceWarApplyResult(False, "bad_goal", wars_doc_n, None)

    war_id = _war_id(a, d, int(tick))
    wars_map = wars_doc_n["wars"]
    if war_id in wars_map:
        return AllianceWarApplyResult(False, "war_already_exists", wars_doc_n, war_id)

    # Prevent multiple concurrent wars between same pair (either direction).
    for wid, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        if str(w.get("status")) in ("declared", "active"):
            a2 = str(w.get("attacker_tag") or "")
            d2 = str(w.get("defender_tag") or "")
            if {a2, d2} == {a, d}:
                return AllianceWarApplyResult(False, "pair_already_at_war", wars_doc_n, str(wid))

    wars_map[war_id] = {
        "war_id": war_id,
        "attacker_tag": a,
        "defender_tag": d,
        "goal": g,
        "status": "declared",
        "declared_tick": int(tick),
        "active_tick": None,
        "ended_tick": None,
        "winner_tag": None,
        "end_reason": None,
    }
    return AllianceWarApplyResult(True, "ok", wars_doc_n, war_id)


def apply_alliance_war_accept(
    wars_doc: Dict[str, Any],
    *,
    tick: int,
    defender_tag: str,
    war_id: str,
) -> AllianceWarApplyResult:
    wars_doc_n = normalize_alliance_wars(wars_doc)
    wid = str(war_id or "").strip()
    w = _get_war(wars_doc_n, wid)
    if w is None:
        return AllianceWarApplyResult(False, "war_not_found", wars_doc_n, wid)
    if str(w.get("status")) != "declared":
        return AllianceWarApplyResult(False, "war_not_declared", wars_doc_n, wid)
    if str(w.get("defender_tag") or "") != str(defender_tag or "").strip():
        return AllianceWarApplyResult(False, "only_defender_can_accept", wars_doc_n, wid)
    w["status"] = "active"
    w["active_tick"] = int(tick)
    return AllianceWarApplyResult(True, "ok", wars_doc_n, wid)


def apply_alliance_war_surrender(
    wars_doc: Dict[str, Any],
    *,
    tick: int,
    surrender_tag: str,
    war_id: str,
) -> AllianceWarApplyResult:
    wars_doc_n = normalize_alliance_wars(wars_doc)
    wid = str(war_id or "").strip()
    w = _get_war(wars_doc_n, wid)
    if w is None:
        return AllianceWarApplyResult(False, "war_not_found", wars_doc_n, wid)
    if str(w.get("status")) not in ("declared", "active"):
        return AllianceWarApplyResult(False, "war_not_active", wars_doc_n, wid)

    a = str(w.get("attacker_tag") or "")
    d = str(w.get("defender_tag") or "")
    s = str(surrender_tag or "").strip()
    if s not in (a, d):
        return AllianceWarApplyResult(False, "not_participant", wars_doc_n, wid)

    winner = d if s == a else a
    w["status"] = "ended"
    w["ended_tick"] = int(tick)
    w["winner_tag"] = str(winner)
    w["end_reason"] = "surrender"
    return AllianceWarApplyResult(True, "ok", wars_doc_n, wid)


def find_active_alliance_war_id_between(
    wars_doc: Dict[str, Any],
    *,
    a_tag: str,
    b_tag: str,
) -> Optional[str]:
    """Return first active/declared alliance war id between two alliance tags.

    Determinism: returns the first matching war by sorted war_id.
    """
    wars_doc_n = normalize_alliance_wars(wars_doc)
    wars_map = wars_doc_n.get("wars")
    if not isinstance(wars_map, dict):
        return None
    a = str(a_tag or "").strip()
    b = str(b_tag or "").strip()
    if not a or not b or a == b:
        return None
    for wid, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        if str(w.get("status")) not in ("declared", "active"):
            continue
        at = str(w.get("attacker_tag") or "")
        dt = str(w.get("defender_tag") or "")
        if {at, dt} == {a, b}:
            return str(wid)
    return None
