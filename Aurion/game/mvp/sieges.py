"""Siege & fortification loop (Sprint G) - deterministic, file-based.

State file (workdir):
  - sieges.json with schema sieges_v1

Design goals:
  - Multi-tick pressure that gates wall damage / breach.
  - Deterministic IDs & ordering.
  - Baseline-safe when world.params.siege_enabled is falsy.

This module contains only pure state transforms (no filesystem IO).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class SiegeApplyResult:
    ok: bool
    reason: str
    sieges: Dict[str, Any]
    siege_id: Optional[str]


def empty_sieges() -> Dict[str, Any]:
    return {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}


def normalize_sieges(doc: Any) -> Dict[str, Any]:
    if not isinstance(doc, dict):
        return empty_sieges()
    smap = doc.get("sieges")
    if not isinstance(smap, dict):
        smap = {}
    return {"schema": "sieges_v1", "schema_version": int(doc.get("schema_version", 1) or 1), "sieges": smap}


def _siege_id(attacker_id: str, defender_id: str, defender_village_id: str, start_tick: int) -> str:
    return f"siege_{attacker_id}_{defender_id}_{defender_village_id}_{int(start_tick)}"


def get_active_siege_between(
    sieges_doc: Dict[str, Any], *, attacker_id: str, defender_id: str, defender_village_id: str
) -> Optional[Dict[str, Any]]:
    doc = normalize_sieges(sieges_doc)
    smap = doc.get("sieges")
    if not isinstance(smap, dict):
        return None
    for _, s in sorted(smap.items(), key=lambda kv: str(kv[0])):
        if not isinstance(s, dict):
            continue
        if str(s.get("status")) != "active":
            continue
        if str(s.get("attacker_id")) != str(attacker_id):
            continue
        if str(s.get("defender_id")) != str(defender_id):
            continue
        if str(s.get("defender_village_id")) != str(defender_village_id):
            continue
        return s
    return None


def get_siege_by_id(sieges_doc: Dict[str, Any], *, siege_id: str) -> Optional[Dict[str, Any]]:
    doc = normalize_sieges(sieges_doc)
    smap = doc.get("sieges")
    if not isinstance(smap, dict):
        return None
    s = smap.get(str(siege_id))
    return s if isinstance(s, dict) else None


def update_siege_tools(
    sieges_doc: Dict[str, Any],
    *,
    ladders_ticks: int,
    ram_start_ticks: int,
    ram_every_ticks: int,
    tower_ticks: int,
) -> Dict[str, Any]:
    """Update derived siege tools (ladders/rams/towers) deterministically.

    This is a pure derivation from progress_ticks.
    """
    doc = normalize_sieges(sieges_doc)
    smap = doc.get("sieges")
    if not isinstance(smap, dict):
        return doc
    lt = int(ladders_ticks)
    rs = int(ram_start_ticks)
    re = int(ram_every_ticks)
    tt = int(tower_ticks)
    if re <= 0:
        re = 1
    for _, s in sorted(smap.items(), key=lambda kv: str(kv[0])):
        if not isinstance(s, dict):
            continue
        if str(s.get("status")) != "active":
            continue
        pt = int(s.get("progress_ticks") or 0)
        ladders_ready = (pt >= lt) if lt > 0 else False
        towers_ready = (pt >= tt) if tt > 0 else False
        rams = 0
        if pt >= rs and rs > 0:
            rams = 1 + ((pt - rs) // re)
        tools = s.get("tools") if isinstance(s.get("tools"), dict) else {}
        if not isinstance(tools, dict):
            tools = {}
        tools["ladders"] = bool(ladders_ready)
        tools["towers"] = bool(towers_ready)
        tools["rams"] = int(rams)
        s["tools"] = tools
    return doc


def has_active_siege_against_player(
    sieges_doc: Dict[str, Any], *, defender_id: str, defender_village_ids: List[str]
) -> bool:
    """Return True if there is any ACTIVE siege targeting defender_id on any of defender_village_ids.

    Determinism:
      - iteration order is sorted by siege_id
      - inputs are treated as sets by normalizing to sorted unique strings
    """
    if not defender_id:
        return False
    ids = sorted({str(x) for x in (defender_village_ids or []) if str(x)})
    if not ids:
        return False
    doc = normalize_sieges(sieges_doc)
    smap = doc.get("sieges")
    if not isinstance(smap, dict):
        return False
    for _, s in sorted(smap.items(), key=lambda kv: str(kv[0])):
        if not isinstance(s, dict):
            continue
        if str(s.get("status")) != "active":
            continue
        if str(s.get("defender_id")) != str(defender_id):
            continue
        if str(s.get("defender_village_id")) in ids:
            return True
    return False


def apply_siege_start(
    sieges_doc: Dict[str, Any],
    *,
    tick: int,
    attacker_id: str,
    defender_id: str,
    attacker_village_id: str,
    defender_village_id: str,
    target_xy: Tuple[int, int],
    wall_level: int,
    siege_min_ticks: int,
    wall_ticks_per_level: int,
) -> SiegeApplyResult:
    doc = normalize_sieges(sieges_doc)
    if not attacker_id or not defender_id:
        return SiegeApplyResult(False, "bad_participants", doc, None)
    if attacker_id == defender_id:
        return SiegeApplyResult(False, "self_siege", doc, None)
    if not attacker_village_id or not defender_village_id:
        return SiegeApplyResult(False, "bad_villages", doc, None)

    existing = get_active_siege_between(
        doc, attacker_id=attacker_id, defender_id=defender_id, defender_village_id=defender_village_id
    )
    if existing is not None:
        return SiegeApplyResult(False, "siege_already_active", doc, str(existing.get("siege_id")))

    sid = _siege_id(attacker_id, defender_id, defender_village_id, int(tick))
    required = int(siege_min_ticks) + int(max(0, int(wall_level))) * int(max(0, int(wall_ticks_per_level)))
    if required <= 0:
        required = 1
    x, y = int(target_xy[0]), int(target_xy[1])

    doc["sieges"][sid] = {
        "schema": "siege_v1",
        "siege_id": sid,
        "status": "active",
        "attacker_id": str(attacker_id),
        "defender_id": str(defender_id),
        "attacker_village_id": str(attacker_village_id),
        "defender_village_id": str(defender_village_id),
        "target_x": int(x),
        "target_y": int(y),
        "start_tick": int(tick),
        "last_progress_tick": int(tick),
        "progress_ticks": 0,
        "required_ticks": int(required),
        "wall_level_at_start": int(max(0, int(wall_level))),
        "reinforce_ticks_added": 0,
        "breach_ready": False,
        "ready_tick": None,
        "ended_tick": None,
        "end_reason": None,
        "tools": {"ladders": False, "rams": 0, "towers": False},
    }
    return SiegeApplyResult(True, "ok", doc, sid)


def apply_siege_reinforce(
    sieges_doc: Dict[str, Any], *, tick: int, siege_id: str, add_ticks: int, max_extra_ticks: int
) -> SiegeApplyResult:
    doc = normalize_sieges(sieges_doc)
    smap = doc.get("sieges")
    if not isinstance(smap, dict):
        return SiegeApplyResult(False, "sieges_missing", doc, siege_id)
    s = smap.get(str(siege_id))
    if not isinstance(s, dict):
        return SiegeApplyResult(False, "siege_not_found", doc, siege_id)
    if str(s.get("status")) != "active":
        return SiegeApplyResult(False, "siege_not_active", doc, siege_id)
    if bool(s.get("breach_ready")):
        return SiegeApplyResult(False, "siege_already_ready", doc, siege_id)
    add = int(add_ticks)
    if add <= 0:
        return SiegeApplyResult(False, "bad_add_ticks", doc, siege_id)
    extra = int(s.get("reinforce_ticks_added") or 0)
    mx = int(max_extra_ticks)
    if mx < 0:
        mx = 0
    allowed = int(mx) - int(extra)
    if allowed <= 0:
        return SiegeApplyResult(False, "reinforce_cap", doc, siege_id)
    use = add if add <= allowed else allowed
    s["required_ticks"] = int(s.get("required_ticks") or 0) + int(use)
    s["reinforce_ticks_added"] = int(extra) + int(use)
    # keep monotonic
    s["last_progress_tick"] = int(tick)
    return SiegeApplyResult(True, "ok", doc, siege_id)


def apply_siege_cancel(sieges_doc: Dict[str, Any], *, tick: int, siege_id: str, reason: str) -> SiegeApplyResult:
    doc = normalize_sieges(sieges_doc)
    smap = doc.get("sieges")
    if not isinstance(smap, dict):
        return SiegeApplyResult(False, "sieges_missing", doc, siege_id)
    s = smap.get(str(siege_id))
    if not isinstance(s, dict):
        return SiegeApplyResult(False, "siege_not_found", doc, siege_id)
    if str(s.get("status")) != "active":
        return SiegeApplyResult(False, "siege_not_active", doc, siege_id)
    s["status"] = "ended"
    s["ended_tick"] = int(tick)
    s["end_reason"] = str(reason or "cancel")
    return SiegeApplyResult(True, "ok", doc, siege_id)


def process_sieges_tick(sieges_doc: Dict[str, Any], *, tick: int) -> Tuple[Dict[str, Any], List[str]]:
    """Advance all active sieges by exactly one progress step for this world tick.

    Returns (updated_doc, newly_ready_siege_ids).
    """
    doc = normalize_sieges(sieges_doc)
    smap = doc.get("sieges")
    if not isinstance(smap, dict):
        return doc, []
    ready_ids: List[str] = []
    for sid, s in sorted(smap.items(), key=lambda kv: str(kv[0])):
        if not isinstance(s, dict):
            continue
        if str(s.get("status")) != "active":
            continue
        last = int(s.get("last_progress_tick") or 0)
        if int(last) >= int(tick):
            continue
        s["last_progress_tick"] = int(tick)
        s["progress_ticks"] = int(s.get("progress_ticks") or 0) + 1
        if not bool(s.get("breach_ready")):
            req = int(s.get("required_ticks") or 0)
            if req <= 0:
                req = 1
            if int(s.get("progress_ticks") or 0) >= int(req):
                s["breach_ready"] = True
                s["ready_tick"] = int(tick)
                ready_ids.append(str(sid))
    return doc, ready_ids
