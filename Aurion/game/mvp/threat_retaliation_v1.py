"""Threat + NPC retaliation (Phase 5, C7 / C7.1).

Pure, deterministic functions that own the retaliation RULES; the tick loop only calls in.

Architecture (C7.1):
- Threat rises ONLY on a really-applied aggression (completed raid/attack, applied CLAIM/CAPTURE),
  idempotently keyed by a stable aggression event_id.
- The SCHEDULER is the existing event queue: scheduling emits a ``RETALIATION_RESOLVE`` event with a
  stable id and ``execute_tick = created_tick + warning_ticks + travel_ticks``. The due-event cursor
  is the SOLE authority for the moment of resolution. ``world["retaliation"]`` holds only metadata
  (cooldown, applied/resolved event ids, and a ``pending`` reference to the event for fast projection);
  it is NOT a second due-scheduler and is reconstructable from the queue (``pending_from_events``).
- Resolution goes through the SAME battle lifecycle as a player attack: the tick loop dispatches
  ``RETALIATION_RESOLVE`` to ``_resolve_battle`` (synthetic NPC attacker, no persisted village), which
  applies losses/loot, writes the standard battle_report_v1 + replay, and updates stats.

No new enemy types, loot tables or meta systems — one weak, survivable first retaliation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

DEFAULTS: Dict[str, int] = {
    "threat_gain_raid": 60,
    "threat_gain_claim": 25,
    "retaliation_threshold": 60,
    "warning_ticks": 8,
    "travel_ticks": 6,
    "cooldown_ticks": 40,
    "max_active_per_player": 1,
    "threat_cap": 300,
    "threat_relief_on_resolve": 40,
    "retaliation_base_militia": 3,
    "retaliation_max_militia": 20,
    "threat_per_extra_unit": 20,
    # C8.1: patrol cost/effect live in defense_rules_v1; wall & training cost/duration come from the
    # real economy (economy_costs / unit_economy via action_preview) — NOT hand-declared here.
}

ATTACKER_ID = "npc_raiders"


def _params(world: Dict[str, Any]) -> Dict[str, int]:
    out = dict(DEFAULTS)
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    over = params.get("retaliation") if isinstance(params.get("retaliation"), dict) else {}
    for k, v in over.items():
        try:
            out[str(k)] = int(v)
        except (TypeError, ValueError) as _e:
            _ = _e  # skip a non-int override (keeps the default)
    return out


def _state(world: Dict[str, Any]) -> Dict[str, Any]:
    st = world.get("retaliation")
    if not isinstance(st, dict):
        st = {}
        world["retaliation"] = st
    st.setdefault("schema", "retaliation_v2")
    if not isinstance(st.get("pending"), dict):
        st["pending"] = {}
    if not isinstance(st.get("cooldown_until"), dict):
        st["cooldown_until"] = {}
    if not isinstance(st.get("applied_aggression_events"), list):
        st["applied_aggression_events"] = []
    if not isinstance(st.get("resolved_retaliation_events"), list):
        st["resolved_retaliation_events"] = []
    if not isinstance(st.get("cancelled_retaliation_events"), list):
        st["cancelled_retaliation_events"] = []
    if not isinstance(st.get("seq"), int):
        st["seq"] = 0
    return st


def _threat(world: Dict[str, Any]) -> Dict[str, Any]:
    th = world.get("threat")
    if not isinstance(th, dict):
        th = {}
        world["threat"] = th
    bp = th.get("by_player")
    if not isinstance(bp, dict):
        bp = {}
        th["by_player"] = bp
    return bp


def player_threat(world: Dict[str, Any], player_id: str) -> int:
    th = world.get("threat")
    if not isinstance(th, dict):
        return 0
    bp = th.get("by_player")
    return int(bp.get(str(player_id)) or 0) if isinstance(bp, dict) else 0


def threat_level_label(value: int, *, wary: int, danger: int) -> str:
    """UX-only band for a threat number. CALM = quiet; WARY = a retaliation can now be provoked
    (>= retaliation_threshold); DANGER = well past the line. Numeric value stays the SSOT."""
    v = int(value)
    if v >= int(danger):
        return "DANGER"
    if v >= int(wary):
        return "WARY"
    return "CALM"


def threat_summary(world: Dict[str, Any], player_id: str, *,
                   incoming: bool = False, eta_ticks: Optional[int] = None,
                   can_cancel: bool = False, cancel_deadline_tick: Optional[int] = None) -> Dict[str, Any]:
    """Player-facing threat block for the status payload — the SAME truth /api/game/threat serves,
    so a persistent 'drawing attention / in danger' signal is visible on the village view BEFORE a
    strike is even scheduled (not only during the retaliation's brief warning window).

    ``incoming``/``eta_ticks`` are supplied by the caller from the already-projected travels (the
    queue-authoritative retaliation projection), so status.travels, the defense banner and this block
    can never disagree, and no second events.jsonl scan is needed."""
    value = player_threat(world, str(player_id))
    p = _params(world)
    wary = int(p["retaliation_threshold"])
    danger = wary * 2
    return {
        "value": int(value),
        "value_100": int(min(100, max(0, value))),
        "level": threat_level_label(value, wary=wary, danger=danger),
        "thresholds": {"wary": int(wary), "danger": int(danger)},
        "incoming": bool(incoming),
        "eta_ticks": (int(eta_ticks) if eta_ticks is not None else None),
        # can_cancel: an inbound strike is still in its warning window, so a PATROL turns it back
        # (keep all loot). Goes False in the travel phase while incoming stays True — so the guided
        # flow offers PATROL only while it actually works.
        "can_cancel": bool(can_cancel),
        "cancel_deadline_tick": (int(cancel_deadline_tick) if cancel_deadline_tick is not None else None),
    }


def record_aggression(world: Dict[str, Any], *, player_id: str, event_id: str, kind: str) -> int:
    """Add threat for a really-applied aggression. Idempotent by aggression event_id. Returns delta."""
    if not player_id or not event_id:
        return 0
    st = _state(world)
    p = _params(world)
    if str(event_id) in st["applied_aggression_events"]:
        return 0
    k = str(kind).lower()
    if k in ("raid", "attack"):
        gain = int(p["threat_gain_raid"])
    elif k in ("claim", "capture", "claim_tile", "capture_tile"):
        gain = int(p["threat_gain_claim"])
    else:
        gain = 0
    if gain <= 0:
        return 0
    st["applied_aggression_events"].append(str(event_id))
    if len(st["applied_aggression_events"]) > 4000:
        del st["applied_aggression_events"][:-4000]
    bp = _threat(world)
    cur = int(bp.get(str(player_id)) or 0)
    new = min(int(p["threat_cap"]), cur + gain)
    bp[str(player_id)] = int(new)
    return int(new - cur)


def _det_strength(threat: int, progress: Dict[str, Any], p: Dict[str, int]) -> Dict[str, int]:
    """Deterministic, weak-first retaliation strength scaling from threat + progress."""
    over = max(0, int(threat) - int(p["retaliation_threshold"]))
    n = int(p["retaliation_base_militia"])
    n += over // max(1, int(p["threat_per_extra_unit"]))
    n += int(progress.get("owned_tiles") or 0) // 3
    n += max(0, int(progress.get("hq_level") or 1) - 1)
    n = max(1, min(int(p["retaliation_max_militia"]), n))
    return {"militia": int(n)}


def compute_retaliation_plan(world: Dict[str, Any], *, player_id: str, tick: int,
                             progress: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Return a retaliation plan if one should be scheduled, else None (per-player cap + cooldown)."""
    st = _state(world)
    p = _params(world)
    threat = player_threat(world, player_id)
    if threat < int(p["retaliation_threshold"]):
        return None
    # CHECKPOINT 0 — per-player cap (pending map is keyed by player_id => one per player).
    active_for_player = 1 if str(player_id) in st["pending"] else 0
    if active_for_player >= int(p["max_active_per_player"]):
        return None
    if int(tick) < int(st["cooldown_until"].get(str(player_id)) or 0):
        return None
    progress = progress or {}
    if progress.get("village_x") is None or progress.get("village_y") is None:
        return None
    st["seq"] = int(st.get("seq") or 0) + 1
    troops = _det_strength(threat, progress, p)
    to_x, to_y = int(progress["village_x"]), int(progress["village_y"])
    travel = int(p["travel_ticks"])
    warn = int(p["warning_ticks"])
    return {
        "id": f"retal_{player_id}_{int(tick)}_{int(st['seq'])}",
        "player_id": str(player_id),
        "defender_village_id": str(progress.get("village_id") or ""),
        "created_tick": int(tick),
        "warning_ticks": int(warn), "travel_ticks": int(travel),
        "warning_until_tick": int(tick) + warn,
        "arrive_tick": int(tick) + warn + travel,
        "from_x": int(to_x) - travel, "from_y": int(to_y),
        "to_x": int(to_x), "to_y": int(to_y),
        "attacker_id": ATTACKER_ID,
        "troops": dict(troops),
        "strength": int(troops.get("militia") or 0),
        "threat_at_schedule": int(threat),
        "source_aggression_event_ids": list(progress.get("source_events") or []),
    }


def retaliation_event(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Build the RETALIATION_RESOLVE event that goes into the existing event queue (the scheduler)."""
    pid = str(plan["player_id"])
    warn = int(plan.get("warning_ticks") or 0)
    travel = int(plan.get("travel_ticks") or 0)
    return {
        "schema": "event_v0", "schema_version": 1,
        "id": str(plan["id"]),
        "retaliation_id": str(plan["id"]),
        "type": "RETALIATION_RESOLVE",
        # execute_tick is consistent with created + warning + travel (asserted in tests).
        "execute_tick": int(plan["created_tick"]) + warn + travel,
        "created_tick": int(plan["created_tick"]),
        "payload": {
            "attacker_id": ATTACKER_ID, "defender_id": pid, "player_id": pid,
            "from": ATTACKER_ID, "to": str(plan.get("defender_village_id") or ""),
            "from_x": int(plan["from_x"]), "from_y": int(plan["from_y"]),
            "to_x": int(plan["to_x"]), "to_y": int(plan["to_y"]),
            "troops": dict(plan.get("troops") or {}),
            "threat_at_schedule": int(plan.get("threat_at_schedule") or 0),
            "retaliation_id": str(plan["id"]),
            "warning_ticks": int(warn), "travel_ticks": int(travel),
            "arrive_tick": int(plan["created_tick"]) + warn + travel,
            "source_aggression_event_ids": list(plan.get("source_aggression_event_ids") or []),
        },
    }


def schedule_retaliation(world: Dict[str, Any], plan: Dict[str, Any]) -> Dict[str, Any]:
    """Record a fast projection reference to the (queued) event and return the event to emit.

    The authoritative scheduled object is the event in the queue; ``pending`` only mirrors it."""
    st = _state(world)
    ev = retaliation_event(plan)
    st["pending"][str(plan["player_id"])] = {
        "retaliation_id": str(plan["id"]),
        "arrive_tick": int(plan["arrive_tick"]),
        "created_tick": int(plan["created_tick"]),
        "warning_ticks": int(plan.get("warning_ticks") or 0),
        # C8: mirror carries the cancel deadline so can_cancel/defense_projection agree with the queue.
        "cancel_deadline_tick": int(plan["created_tick"]) + int(plan.get("warning_ticks") or 0),
        "from_x": int(plan["from_x"]), "from_y": int(plan["from_y"]),
        "to_x": int(plan["to_x"]), "to_y": int(plan["to_y"]),
        "troops": dict(plan.get("troops") or {}),
        "defender_id": str(plan["player_id"]),
    }
    return ev


def list_active_retaliations(world: Dict[str, Any], player_id: Optional[str] = None) -> List[Dict[str, Any]]:
    st = _state(world)
    if player_id is not None:
        pl = st["pending"].get(str(player_id))
        return [pl] if pl else []
    return list(st["pending"].values())


def pending_from_events(events: List[Dict[str, Any]], *, tick: int,
                        resolved_ids: Optional[List[str]] = None,
                        cancelled_ids: Optional[List[str]] = None) -> Dict[str, Dict[str, Any]]:
    """Reconstruct the pending map purely from the event queue (CHECKPOINT A #6 — proves pending is
    only a mirror). A pending retaliation = a RETALIATION_RESOLVE event whose execute_tick is in the
    future and which has been neither resolved (C7) nor cancelled (C8 — early PATROL)."""
    done = set(str(x) for x in (resolved_ids or [])) | set(str(x) for x in (cancelled_ids or []))
    out: Dict[str, Dict[str, Any]] = {}
    for e in events or []:
        if not isinstance(e, dict) or str(e.get("type") or "") != "RETALIATION_RESOLVE":
            continue
        if str(e.get("id") or "") in done:
            continue
        if int(e.get("execute_tick") or 0) <= int(tick):
            continue
        p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        pid = str(p.get("defender_id") or p.get("player_id") or "")
        if not pid:
            continue
        _created = int(e.get("created_tick") or 0)
        _warn = int(p.get("warning_ticks") or 0)
        out[pid] = {"retaliation_id": str(e.get("id") or ""), "arrive_tick": int(e.get("execute_tick") or 0),
                    "created_tick": _created,
                    "warning_ticks": _warn,
                    # C8: raiders can be turned back by a PATROL only while they still muster (warning
                    # window). Once they depart (travel phase) the strike can no longer be cancelled.
                    "cancel_deadline_tick": _created + _warn,
                    "from_x": int(p.get("from_x") or 0), "from_y": int(p.get("from_y") or 0),
                    "to_x": int(p.get("to_x") or 0), "to_y": int(p.get("to_y") or 0),
                    "troops": dict(p.get("troops") or {}), "defender_id": pid}
    return out


_RETAL_EVENT_TYPES = ("RETALIATION_RESOLVE", "RETALIATION_CANCELLED")
_COMPLETION_EVENT_TYPES = ("BUILD_FINISHED", "TRAIN_COMPLETE")
# Bounded tail for non-authoritative UI evidence (BUILD/TRAIN commitment lookup only).
_DEFENSE_UI_EVIDENCE_TAIL_LINES = 2000
# Test hook: incremented when bounded UI evidence reader runs (not authoritative recovery).
_defense_ui_evidence_tail_reads = 0


def _read_authoritative_retaliation_events(workdir: Any) -> List[Dict[str, Any]]:
    """Full scan of events.jsonl for retaliation lifecycle types (authoritative recovery)."""
    p = Path(str(workdir)) / "events.jsonl"
    if not p.is_file():
        return []
    allowed = set(_RETAL_EVENT_TYPES)
    out: List[Dict[str, Any]] = []
    try:
        with p.open(encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if not ln:
                    continue
                e = _parse_json_object(ln)
                if isinstance(e, dict) and str(e.get("type") or "") in allowed:
                    out.append(e)
    except OSError:
        return []
    return out


def _jsonl_tail_lines(path: Path, max_lines: int) -> List[str]:
    """Return up to the last max_lines non-empty lines without allocating a full-file line list."""
    max_lines = int(max_lines)
    if max_lines <= 0 or not path.is_file():
        return []
    try:
        size = path.stat().st_size
        if size <= 0:
            return []
        chunk = 65536
        pos = size
        buf = b""
        raw: List[bytes] = []
        while pos > 0 and len(raw) < max_lines:
            read_sz = min(chunk, pos)
            pos -= read_sz
            with path.open("rb") as fh:
                fh.seek(pos)
                buf = fh.read(read_sz) + buf
            parts = buf.split(b"\n")
            buf = parts[0]
            for part in reversed(parts[1:]):
                if part.strip():
                    raw.insert(0, part)
                    if len(raw) >= max_lines:
                        break
        if buf.strip() and len(raw) < max_lines:
            raw.insert(0, buf)
        return [ln.decode("utf-8") for ln in raw[-max_lines:]]
    except OSError:
        return []


def _parse_json_object(raw: str) -> Optional[Dict[str, Any]]:
    """Parse one best-effort JSONL record; malformed lines are not evidence."""
    try:
        value = json.loads(raw)
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _bounded_ui_evidence_from_jsonl_tail(workdir: Any, types: tuple,
                                         *, max_lines: int = _DEFENSE_UI_EVIDENCE_TAIL_LINES) -> List[Dict[str, Any]]:
    """Non-authoritative tail scan for recent BUILD/TRAIN presentation evidence only."""
    global _defense_ui_evidence_tail_reads
    _defense_ui_evidence_tail_reads += 1
    allowed = {str(t) for t in types}
    p = Path(str(workdir)) / "events.jsonl"
    out: List[Dict[str, Any]] = []
    for ln in _jsonl_tail_lines(p, int(max_lines)):
        ln = ln.strip()
        if not ln:
            continue
        e = _parse_json_object(ln)
        if isinstance(e, dict) and str(e.get("type") or "") in allowed:
            out.append(e)
    return out


def _read_retaliation_events(workdir: Any) -> List[Dict[str, Any]]:
    """Authoritative retaliation lifecycle events (full log scan; never a fixed tail)."""
    return _read_authoritative_retaliation_events(workdir)


def _cancelled_ids_from_events(events: List[Dict[str, Any]]) -> set:
    """Authoritative set of cancelled retaliation_ids = every RETALIATION_CANCELLED event's target."""
    out = set()
    for e in events or []:
        if not isinstance(e, dict) or str(e.get("type") or "") != "RETALIATION_CANCELLED":
            continue
        pl = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        rid = str(pl.get("retaliation_id") or e.get("retaliation_id") or "")
        if rid:
            out.add(rid)
    return out


def reconstruct_retaliation_state(events: List[Dict[str, Any]], *, tick: int) -> Dict[str, Any]:
    """Pure, event-log-authoritative reconstruction of the whole retaliation state (C8.1 R2).

    Returns ``{"pending": {pid: {...}}, "cancelled_ids": [...], "resolved_ids": [...]}`` derived only
    from events.jsonl lines — no world state. A RETALIATION_CANCELLED event turns its target strike
    off (so a stale world mirror can neither resurrect a cancelled strike nor cancel a live one)."""
    cancelled = _cancelled_ids_from_events(events)
    pending = pending_from_events(events, tick=int(tick), cancelled_ids=list(cancelled))
    resolved = set()
    for e in events or []:
        if not isinstance(e, dict) or str(e.get("type") or "") != "RETALIATION_RESOLVE":
            continue
        rid = str(e.get("id") or "")
        if not rid or rid in cancelled:
            continue
        # a due (execute_tick <= tick), non-cancelled strike has been resolved by the due-event cursor.
        if int(e.get("execute_tick") or 0) <= int(tick):
            resolved.add(rid)
    return {"pending": pending, "cancelled_ids": sorted(cancelled), "resolved_ids": sorted(resolved)}


def authoritative_cancelled_ids(workdir: Any) -> set:
    """Cancelled retaliation_ids straight from events.jsonl (used by apply_event so a cancelled strike
    is honoured even if the world mirror was lost, and a stale mirror cannot fake a cancel)."""
    return _cancelled_ids_from_events(_read_retaliation_events(workdir))


def load_pending(workdir: Any, world: Dict[str, Any], tick: int, *, reconcile: bool = True) -> Dict[str, Dict[str, Any]]:
    """THE single shared read/projection. The event QUEUE is authoritative: pending retaliations are
    derived from unresolved RETALIATION_RESOLVE events (events.jsonl). The world.retaliation.pending
    map is only a cache — it is reconciled here (stale entries dropped, missing rebuilt). Used by tick
    scheduling, status.travels and /api/game/threat so all surfaces agree with the queue."""
    st = world.get("retaliation") if isinstance(world, dict) else None
    resolved = (st.get("resolved_retaliation_events") if isinstance(st, dict) else None) or []
    events = _read_retaliation_events(workdir)
    # C8.1 R2/R3: cancelled ids come from RETALIATION_CANCELLED EVENTS (event-log authority), never
    # from the world mirror — so a stale mirror can neither fake a cancel nor lose a real one.
    recon = reconstruct_retaliation_state(events, tick=int(tick))
    cancelled_auth = list(recon["cancelled_ids"])
    auth = pending_from_events(events, tick=int(tick), resolved_ids=resolved, cancelled_ids=cancelled_auth)
    if reconcile and isinstance(world, dict):
        s = _state(world)
        if s.get("pending") != auth:
            s["pending"] = dict(auth)  # cache := authority (drops stale, adds missing)
        # reconcile the cancelled mirror to the event log too (drop stale, add missing).
        if sorted(str(x) for x in (s.get("cancelled_retaliation_events") or [])) != sorted(cancelled_auth):
            s["cancelled_retaliation_events"] = list(cancelled_auth)
    return auth


def retaliation_projection(world: Dict[str, Any], player_id: str, tick: int) -> Optional[Dict[str, Any]]:
    """A travel_v1-shaped item for the existing incoming/march UI (None if none pending).

    NOTE: callers that want queue authority (status.travels, /api/game/threat) must call
    ``load_pending(workdir, world, tick)`` first so the mirror is reconciled from the event queue."""
    st = world.get("retaliation")
    if not isinstance(st, dict):
        return None
    pl = (st.get("pending") or {}).get(str(player_id))
    if not pl:
        return None
    if int(pl["arrive_tick"]) <= int(tick):
        return None
    return {
        "schema": "travel_v1", "phase": "inbound", "event_id": str(pl["retaliation_id"]),
        "retaliation_id": str(pl["retaliation_id"]),
        "type": "RETALIATION_RESOLVE", "travel_type": "RETALIATION_RESOLVE",
        "execute_tick": int(pl["arrive_tick"]), "sent_tick": int(pl["created_tick"]),
        "from_x": int(pl["from_x"]), "from_y": int(pl["from_y"]),
        "to_x": int(pl["to_x"]), "to_y": int(pl["to_y"]),
        "total_ticks": int(pl["arrive_tick"]) - int(pl["created_tick"]),
        "attacker_id": ATTACKER_ID, "defender_id": str(player_id),
        "mission": "retaliation", "troop_hint": "infantry",
        "hostile": True, "direction": "inbound", "eta_ticks": max(0, int(pl["arrive_tick"]) - int(tick)),
        # A strike can be turned back by a PATROL only during its warning window (tick < deadline).
        # Surfacing this lets status.threat / the guided flow offer PATROL only while it still works
        # (not as a dead CTA in the travel phase). Same rule as can_cancel_retaliation / defense_projection.
        "cancel_deadline_tick": int(pl.get("cancel_deadline_tick") or 0),
        "can_cancel": bool(int(tick) < int(pl.get("cancel_deadline_tick") or 0)),
    }


def on_retaliation_resolved(world: Dict[str, Any], ev: Dict[str, Any], tick: int) -> None:
    """Post-resolution bookkeeping (called AFTER the shared battle lifecycle applied the result).
    Idempotent by event id: clears the pending reference, sets cooldown, relieves threat."""
    st = _state(world)
    eid = str(ev.get("id") or "")
    if not eid or eid in st["resolved_retaliation_events"]:
        return
    p = _params(world)
    payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    pid = str(payload.get("defender_id") or payload.get("player_id") or "")
    st["resolved_retaliation_events"].append(eid)
    if len(st["resolved_retaliation_events"]) > 4000:
        del st["resolved_retaliation_events"][:-4000]
    if pid:
        cur = player_threat(world, pid)
        _threat(world)[pid] = max(0, cur - int(p["threat_relief_on_resolve"]))
        st["cooldown_until"][pid] = int(tick) + int(p["cooldown_ticks"])
        st["pending"].pop(pid, None)


# --------------------------------------------------------------------------------------------------
# C8 — defense decision (early cancel + pre-attack projection). Pure/deterministic; the tick loop and
# API call in. No new combat maths: fortify/train affect the SAME battle because it reads live village
# state at the due tick, so anything completed strictly before arrive_tick counts and anything later
# does not. The only new lifecycle branch is a CANCELLED strike, which resolves to a no-op.
# --------------------------------------------------------------------------------------------------

def is_cancelled(world: Dict[str, Any], retaliation_id: str) -> bool:
    st = world.get("retaliation")
    return isinstance(st, dict) and str(retaliation_id) in (st.get("cancelled_retaliation_events") or [])


def _pending_for(world: Dict[str, Any], player_id: str) -> Optional[Dict[str, Any]]:
    st = world.get("retaliation")
    if not isinstance(st, dict):
        return None
    return (st.get("pending") or {}).get(str(player_id))


def can_cancel_retaliation(world: Dict[str, Any], player_id: str, tick: int) -> bool:
    """A scheduled strike can be turned back only during its warning window (tick < cancel deadline)."""
    pl = _pending_for(world, player_id)
    if not pl:
        return False
    return int(tick) < int(pl.get("cancel_deadline_tick") or 0)


def cancel_retaliation(world: Dict[str, Any], *, player_id: str, tick: int, by: str = "patrol") -> Dict[str, Any]:
    """Early-PATROL cancel. Idempotent (a second call after the strike is gone is a harmless no-op, so
    a defensive action is never charged twice). On a real cancel it marks the id CANCELLED (so the due
    RETALIATION_RESOLVE becomes a no-op), clears the pending mirror and opens the cooldown, and returns
    a durable RETALIATION_CANCELLED record for the event log + feed. It does NOT change threat (R1)."""
    st = _state(world)
    pl = (st.get("pending") or {}).get(str(player_id))
    if not pl:
        return {"cancelled": False, "reason_key": "defense.cancel.none_pending", "retaliation_id": None, "record": None}
    rid = str(pl.get("retaliation_id") or "")
    if rid in st["cancelled_retaliation_events"]:
        return {"cancelled": False, "reason_key": "defense.cancel.already", "retaliation_id": rid, "record": None}
    deadline = int(pl.get("cancel_deadline_tick") or 0)
    if int(tick) >= deadline:
        return {"cancelled": False, "reason_key": "defense.cancel.too_late", "retaliation_id": rid,
                "record": None, "cancel_deadline_tick": deadline}
    p = _params(world)
    st["cancelled_retaliation_events"].append(rid)
    if len(st["cancelled_retaliation_events"]) > 4000:
        del st["cancelled_retaliation_events"][:-4000]
    st["pending"].pop(str(player_id), None)
    # R1: cancelling only removes the pending strike and opens the cooldown. It does NOT touch threat
    # — the PATROL that triggered it already applied its own -threat, and threat_relief_on_resolve is
    # reserved for a strike that actually LANDED (on_retaliation_resolved). No double reduction.
    st["cooldown_until"][str(player_id)] = int(tick) + int(p["cooldown_ticks"])
    record = {"schema": "retaliation_cancelled_v1", "type": "RETALIATION_CANCELLED",
              "retaliation_id": rid, "player_id": str(player_id), "cancelled_tick": int(tick),
              "by": str(by), "reason_key": "defense.cancel.patrol"}
    return {"cancelled": True, "reason_key": "defense.cancel.patrol", "retaliation_id": rid, "record": record}


def _resources_of(village: Dict[str, Any]) -> Dict[str, int]:
    r = village.get("resources") if isinstance(village.get("resources"), dict) else {}
    return {k: int(r.get(k) or 0) for k in ("wood", "clay", "iron", "food")}


def _can_afford(resources: Dict[str, int], cost: Dict[str, Any]) -> bool:
    return all(int(resources.get(str(k), 0)) >= int(v) for k, v in (cost or {}).items())


def _max_affordable(resources: Dict[str, int], cost: Dict[str, Any]) -> int:
    best: Optional[int] = None
    for k, v in (cost or {}).items():
        v = int(v)
        if v <= 0:
            continue
        can = int(resources.get(str(k), 0)) // v
        best = can if best is None else min(best, can)
    return best if best is not None else 10 ** 9  # free -> money is not the constraint


# The defense projection recommends whole, real player actions — a batch of TRAIN (the Army UI trains
# in +1/+5 steps) rather than pretending each unit is its own job (unit_train_duration is amount-
# independent in this economy: 1 or 8 militia finish in the same base duration; only cost scales).
_TRAIN_BATCH_AMOUNT = 5
# The queue cap is NOT hard-coded here: it is read from the same ruleset params the TRAIN command
# uses (get_ruleset(world).params.max_train_queue_len). The single default lives in defense_rules.


def _max_train_queue_len(world: Dict[str, Any]) -> int:
    from game.mvp.rulesets import get_ruleset
    from game.mvp import defense_rules_v1 as dr
    try:
        params = (get_ruleset(world) or {}).get("params") or {}
    except (TypeError, KeyError, ValueError):
        params = {}
    return int(params.get("max_train_queue_len", dr.DEFAULT_MAX_TRAIN_QUEUE_LEN)
               or dr.DEFAULT_MAX_TRAIN_QUEUE_LEN)


def _queue_info(village: Dict[str, Any], tick: int, *, active_key: Optional[str], queue_key: str,
                max_len: int) -> Dict[str, Any]:
    """Real state of a build/train queue: when active + queued work finishes, the earliest a NEW job
    could start, and whether the queue is empty vs merely enqueue-able. queue_free != can_enqueue —
    the engine may accept a job onto a busy queue, but it will WAIT behind the active/queued jobs."""
    tick = int(tick)
    finishes: List[int] = []
    active_finish: Optional[int] = None
    a = village.get(active_key) if (active_key and isinstance(village.get(active_key), dict)) else None
    if isinstance(a, dict) and a.get("active") is True:
        active_finish = int(a.get("finish_tick") or tick)
        finishes.append(active_finish)
    queue = village.get(queue_key) if isinstance(village.get(queue_key), list) else []
    for job in queue:
        if isinstance(job, dict):
            finishes.append(int(job.get("finish_tick") or job.get("complete_tick")
                                or job.get("ready_tick") or tick))
    earliest_start = max([tick] + finishes)
    return {
        "active_finish_tick": active_finish,
        "queued_jobs": int(len(queue)),
        "earliest_start_tick": int(earliest_start),
        "queue_free": bool(active_finish is None and len(queue) == 0),
        "can_enqueue": bool(max_len <= 0 or len(queue) < int(max_len)),
    }


def _job_accepted_tick(job: Dict[str, Any]) -> int:
    return int(job.get("start_tick") or job.get("started_tick") or 0)


def _committed_defense_action(vv: Dict[str, Any], *, tick: int, arrive_tick: int, strike_created_tick: int,
                              retaliation_id: str, workdir: Any, village_id: str) -> Optional[Dict[str, Any]]:
    """In-flight or completed wall/train accepted AFTER this strike began (not pre-warning queue jobs)."""
    from game.mvp import defense_rules_v1 as dr

    tick = int(tick)
    arrive = int(arrive_tick)
    since = int(strike_created_tick)
    rid = str(retaliation_id or "")
    vid = str(village_id or "")
    bld = vv.get("buildings") if isinstance(vv.get("buildings"), dict) else {}
    _w = bld.get("wall")
    wall_level = int(_w.get("level") or 0) if isinstance(_w, dict) else int(_w or 0)

    def _wall_payload(*, status: str, queue_position: int, start_tick: int, completion_tick: int,
                      target_level: int, tx_id: str, job_id: str) -> Dict[str, Any]:
        delta = dr.wall_defense_bonus(target_level) - dr.wall_defense_bonus(wall_level)
        before = completion_tick <= arrive
        return {
            "kind": "wall", "action": "VILLAGE_BUILD_START", "building": "wall", "status": status,
            "queue_position": int(queue_position), "start_tick": int(start_tick),
            "completion_tick": int(completion_tick), "arrive_tick": arrive,
            "completes_before_attack": bool(before),
            "defense_delta": int(delta) if before else 0,
            "target_level": int(target_level),
            "retaliation_id": rid, "command_id": str(tx_id or ""), "job_id": str(job_id or ""),
            "accepted_tick": int(start_tick), "village_id": vid,
        }

    def _train_payload(*, status: str, queue_position: int, start_tick: int, completion_tick: int,
                       amount: int, event_id: str) -> Dict[str, Any]:
        before = completion_tick <= arrive
        delta = int(amount) * dr.unit_defense("militia") if before else 0
        return {
            "kind": "train", "action": "TRAIN", "unit": "militia", "status": status,
            "queue_position": int(queue_position), "amount": int(amount),
            "start_tick": int(start_tick), "completion_tick": int(completion_tick),
            "arrive_tick": arrive, "completes_before_attack": bool(before),
            "defense_delta": int(delta),
            "retaliation_id": rid, "command_id": str(event_id or ""), "event_id": str(event_id or ""),
            "accepted_tick": int(start_tick), "village_id": vid,
        }

    # Wall command-accept ticks from event log (BUILD_START = command accept; BUILD_STARTED = active start).
    wall_accept: Dict[str, int] = {}
    for e in _bounded_ui_evidence_from_jsonl_tail(workdir, ("BUILD_START", "BUILD_STARTED")):
        pl = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        if str(pl.get("village_id") or "") != vid or str(pl.get("building") or "") != "wall":
            continue
        tx = str(pl.get("tx_id") or "")
        if not tx:
            continue
        ex = int(e.get("execute_tick") or 0)
        if str(e.get("type") or "") == "BUILD_START":
            wall_accept[tx] = ex
        elif tx not in wall_accept:
            wall_accept[tx] = ex

    def _wall_accepted_tick(job: Dict[str, Any]) -> int:
        tx = str(job.get("tx_id") or "")
        if tx and tx in wall_accept:
            return int(wall_accept[tx])
        return _job_accepted_tick(job)

    wall_candidates: List[tuple] = []  # (accepted_tick, payload)
    ba = vv.get("build_active") if isinstance(vv.get("build_active"), dict) else {}
    if ba.get("active") is True and str(ba.get("building") or "") == "wall":
        st = _wall_accepted_tick(ba)
        if st >= since:
            target = int(ba.get("level_to") or ba.get("to_level") or wall_level + 1)
            tx = str(ba.get("tx_id") or "")
            wall_candidates.append((st, _wall_payload(
                status="active", queue_position=0, start_tick=st,
                completion_tick=int(ba.get("finish_tick") or tick), target_level=target,
                tx_id=tx, job_id=str(ba.get("job_id") or ""),
            )))

    bq = vv.get("build_queue") if isinstance(vv.get("build_queue"), list) else []
    q_offset = 1 if ba.get("active") is True else 0
    for i, job in enumerate(bq):
        if not isinstance(job, dict) or str(job.get("building") or "") != "wall":
            continue
        st = _wall_accepted_tick(job)
        if st < since:
            continue
        target = int(job.get("level_to") or job.get("to_level") or wall_level + 1)
        tx = str(job.get("tx_id") or "")
        wall_candidates.append((st, _wall_payload(
            status="queued", queue_position=q_offset + i, start_tick=st,
            completion_tick=int(job.get("finish_tick") or tick), target_level=target,
            tx_id=tx, job_id=str(job.get("job_id") or ""),
        )))

    train_candidates: List[tuple] = []
    tq = vv.get("train_queue") if isinstance(vv.get("train_queue"), list) else []
    for i, job in enumerate(tq):
        if not isinstance(job, dict) or str(job.get("unit") or "") != "militia":
            continue
        st = _job_accepted_tick(job)
        if st < since:
            continue
        amount = int(job.get("amount") or 0)
        finish = int(job.get("complete_tick") or job.get("ready_tick") or tick)
        eid = str(job.get("event_id") or "")
        train_candidates.append((st, _train_payload(
            status="queued", queue_position=i, start_tick=st, completion_tick=finish,
            amount=amount, event_id=eid,
        )))

    # Pick the latest post-warning commitment (wall vs train).
    best: Optional[Dict[str, Any]] = None
    best_tick = -1
    if wall_candidates:
        wt, wp = max(wall_candidates, key=lambda t: t[0])
        best, best_tick = wp, wt
    if train_candidates:
        tt, tp = max(train_candidates, key=lambda t: t[0])
        if tt > best_tick:
            best, best_tick = tp, tt

    if best:
        return best

    # Completed: match finish events to the same post-warning command identity (bounded tail).
    wall_starts = {tx: ex for tx, ex in wall_accept.items() if int(ex) >= since}

    from game.mvp.unit_economy import unit_train_duration

    train_starts: Dict[str, tuple] = {}
    for e in _bounded_ui_evidence_from_jsonl_tail(workdir, ("TRAIN_COMPLETE",)):
        ex = int(e.get("execute_tick") or 0)
        if ex > tick:
            continue
        pl = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        if str(pl.get("village_id") or "") != vid or str(pl.get("unit") or "") != "militia":
            continue
        amount = int(pl.get("amount") or 0)
        unit = str(pl.get("unit") or "militia")
        dur = int(unit_train_duration(unit, amount=amount))
        st = ex - dur
        if st < since:
            continue
        eid = str(e.get("id") or "")
        if eid:
            train_starts[eid] = (st, amount)

    completed_candidates: List[tuple] = []
    for e in _bounded_ui_evidence_from_jsonl_tail(workdir, _COMPLETION_EVENT_TYPES):
        ex = int(e.get("execute_tick") or 0)
        if ex < since or ex > tick:
            continue
        pl = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        if str(pl.get("village_id") or "") != vid:
            continue
        et = str(e.get("type") or "")
        if et == "BUILD_FINISHED" and str(pl.get("building") or "") == "wall":
            tx = str(pl.get("tx_id") or "")
            if tx not in wall_starts:
                continue
            st = int(wall_starts[tx])
            target = int(pl.get("level_to") or 0)
            completed_candidates.append((st, _wall_payload(
                status="completed", queue_position=-1, start_tick=st, completion_tick=ex,
                target_level=target, tx_id=tx, job_id=str(pl.get("job_id") or ""),
            )))
        elif et == "TRAIN_COMPLETE" and str(pl.get("unit") or "") == "militia":
            eid = str(e.get("id") or "")
            if eid not in train_starts:
                continue
            st, amount = train_starts[eid]
            completed_candidates.append((st, _train_payload(
                status="completed", queue_position=-1, start_tick=st, completion_tick=ex,
                amount=amount, event_id=eid,
            )))

    if completed_candidates:
        _st, cp = max(completed_candidates, key=lambda t: t[0])
        return cp

    return None


def _find_retaliation_report(workdir: Any, player_id: str, retaliation_id: str, *, cancelled: bool) -> Optional[Dict[str, Any]]:
    """Locate the authoritative report file for a cancelled or resolved retaliation."""
    try:
        rep_dir = Path(str(workdir)) / "reports"
        if not rep_dir.is_dir():
            return None
        if cancelled:
            for p in sorted(rep_dir.glob(f"threat_patrol_*_{player_id}.json"), reverse=True):
                try:
                    r = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, ValueError, json.JSONDecodeError):
                    r = None
                if not isinstance(r, dict):
                    continue
                if str(r.get("player_id") or "") == str(player_id):
                    return {"report_id": p.stem, "kind": "RETALIATION_CANCELLED", "schema": str(r.get("schema") or "")}
            return None
        for p in sorted(rep_dir.glob(f"battle_retal_{player_id}_*.json"), reverse=True):
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, json.JSONDecodeError):
                r = None
            if not isinstance(r, dict):
                continue
            if str(r.get("event_id") or r.get("retaliation_id") or "") == str(retaliation_id):
                wl = str(r.get("winner") or "")
                if wl == "DEFENDER":
                    outcome = "defender_win"
                    next_action = {"label_key": "report.action.inspect_map", "tab": "map"}
                elif wl == "ATTACKER":
                    outcome = "defender_loss"
                    next_action = {"label_key": "report.action.rebuild_army", "tab": "army"}
                else:
                    outcome = "defender_loss"
                    next_action = {"label_key": "report.action.rebuild_army", "tab": "army"}
                dloss = (r.get("losses") or {}).get("defender") if isinstance(r.get("losses"), dict) else {}
                loot = r.get("loot") if isinstance(r.get("loot"), dict) else {}
                return {
                    "report_id": p.stem, "kind": "RETALIATION_RESULT", "schema": str(r.get("schema") or ""),
                    "outcome": outcome,
                    "winner": wl,
                    "defender_losses": {str(k): int(v or 0) for k, v in (dloss or {}).items() if int(v or 0)},
                    "loot_stolen": {str(k): int(v or 0) for k, v in (loot or {}).items() if int(v or 0)},
                    "next_action": next_action,
                }
    except OSError:
        return None
    return None


def defense_lifecycle_outcome(workdir: Any, world: Dict[str, Any], player_id: str, tick: int) -> Dict[str, Any]:
    """Read-only post-strike lifecycle truth from events + reports (never client-inferred)."""
    events = _read_retaliation_events(workdir)
    recon = reconstruct_retaliation_state(events, tick=int(tick))
    cancelled = set(recon["cancelled_ids"])
    resolved = set(recon["resolved_ids"])
    best: Optional[tuple] = None  # (execute_tick, phase, retaliation_id, event)
    pid = str(player_id)
    for e in events:
        et = str(e.get("type") or "")
        ex = int(e.get("execute_tick") or 0)
        if ex > int(tick):
            continue
        pl = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        ep = str(pl.get("defender_id") or pl.get("player_id") or "")
        if et == "RETALIATION_CANCELLED":
            rid = str(pl.get("retaliation_id") or "")
            if ep == pid and rid:
                if best is None or ex >= best[0]:
                    best = (ex, "cancelled", rid, e)
        elif et == "RETALIATION_RESOLVE":
            rid = str(e.get("id") or "")
            def_id = str(pl.get("defender_id") or pl.get("player_id") or "")
            if rid in resolved and rid not in cancelled and def_id == pid:
                if best is None or ex >= best[0]:
                    best = (ex, "resolved", rid, e)
    if not best:
        return {"phase": "none", "retaliation_id": None}
    _ex, phase, rid, _ev = best
    rep = _find_retaliation_report(workdir, pid, rid, cancelled=(phase == "cancelled"))
    out: Dict[str, Any] = {
        "phase": phase, "retaliation_id": rid,
        "resolve_tick": int(_ex),
    }
    if phase == "cancelled":
        out["outcome"] = "cancelled"
        out["report_kind"] = "RETALIATION_CANCELLED"
        out["next_action"] = {"label_key": "report.action.inspect_map", "tab": "map"}
    else:
        out["outcome"] = (rep or {}).get("outcome") or "defender_loss"
        out["report_kind"] = "RETALIATION_RESULT"
        out["next_action"] = (rep or {}).get("next_action")
    if rep:
        out["report_id"] = rep.get("report_id")
        if phase == "resolved":
            out["defender_losses"] = rep.get("defender_losses") or {}
            out["loot_stolen"] = rep.get("loot_stolen") or {}
            out["winner"] = rep.get("winner")
    committed = None
    st = world.get("retaliation") if isinstance(world, dict) else {}
    if isinstance(st, dict):
        committed = (st.get("last_committed_defense") or {}).get(pid)
    if committed:
        out["committed_kind"] = committed
    return out


def defense_projection(world: Dict[str, Any], villages: Dict[str, Any], player_id: str,
                       tick: int, *, workdir: Any = None) -> Optional[Dict[str, Any]]:
    """The single pre-attack defense read for the UI/API. Every option (patrol / fortify / train) is
    priced and timed from the REAL game economy (action_preview + economy_costs + unit_economy) and the
    REAL build/train queues, and the defence maths are the shared battle values (defense_rules). An
    option is only RECOMMENDED when it is actually executable (affordable + fits the timeline). No
    hand-rolled client truths. None if none pending."""
    from game.mvp.action_preview_v1 import preview_build, preview_train
    from game.mvp import defense_rules_v1 as dr

    pl = _pending_for(world, player_id)
    if not pl:
        return None
    arrive = int(pl.get("arrive_tick") or 0)
    if arrive <= int(tick):
        return None
    eta = max(0, arrive - int(tick))
    deadline = int(pl.get("cancel_deadline_tick") or 0)
    can_cancel = int(tick) < deadline
    troops = {str(k): int(v) for k, v in (pl.get("troops") or {}).items() if int(v or 0)}
    atk_strength = sum(troops.values())

    pv = _player_village(villages, player_id)
    vv: Dict[str, Any] = pv[1] if pv else {}
    _tr = vv.get("troops") if isinstance(vv.get("troops"), dict) else {}
    defenders = {str(k): int(v) for k, v in _tr.items() if int(v or 0)}
    bld = vv.get("buildings") if isinstance(vv.get("buildings"), dict) else {}
    _w = bld.get("wall")
    wall_level = int(_w.get("level") or 0) if isinstance(_w, dict) else int(_w or 0)
    resources = _resources_of(vv)
    def_power = dr.total_unit_defense(defenders) + dr.wall_defense_bonus(wall_level)
    cur_threat = player_threat(world, player_id)

    def _disabled_key(reason: Optional[str]) -> Optional[str]:
        return ("defense.disabled." + str(reason)) if reason else None

    # --- PATROL: command-parity enabled (affordable) + defense-available (also still in warning window) ---
    patrol_r = dr.patrol_rules()
    patrol_afford = int(resources.get("food", 0)) >= int(patrol_r["food_cost"])
    patrol_reason = dr.patrol_disabled_reason(vv)          # command would-reject reason (or None)
    patrol_enabled = patrol_reason is None
    patrol_available = bool(patrol_enabled and can_cancel)
    patrol = {
        "action": "PATROL", "food_cost": int(patrol_r["food_cost"]), "cost": {"food": int(patrol_r["food_cost"])},
        "duration_ticks": 0, "can_afford": bool(patrol_afford), "can_cancel": bool(can_cancel),
        "enabled": bool(patrol_enabled), "disabled_reason_key": _disabled_key(patrol_reason),
        "available": bool(patrol_available), "threat_reduction": int(patrol_r["threat_reduction"]),
        "resulting_threat": max(0, int(cur_threat) - int(patrol_r["threat_reduction"])),
        "effect": {"cancels_strike": bool(patrol_available)},
        "deadline_tick": int(deadline), "effect_key": "defense.patrol.cancels",
    }

    # --- WALL (one level via VILLAGE_BUILD_START): real cost/duration + real build queue wait + delta ---
    wq = _queue_info(vv, tick, active_key="build_active", queue_key="build_queue", max_len=0)
    wall_pv = preview_build(vv, None, world, building="wall", target_level=int(wall_level) + 1)
    wall_cost = dict(wall_pv.get("cost") or {})
    wall_dur = int(wall_pv.get("duration_ticks") or 0)
    wall_completion = int(wq["earliest_start_tick"]) + wall_dur
    wall_afford = _can_afford(resources, wall_cost)
    wall_before = wall_completion <= arrive
    wall_delta = dr.wall_defense_bonus(wall_level + 1) - dr.wall_defense_bonus(wall_level)
    wall_reason = dr.wall_build_disabled_reason(vv, cost=wall_cost)
    wall_enabled = wall_reason is None
    wall = {
        "action": "VILLAGE_BUILD_START", "building": "wall", "target_level": int(wall_level) + 1,
        "cost": wall_cost, "can_afford": bool(wall_afford), "duration_ticks": int(wall_dur),
        "enabled": bool(wall_enabled), "disabled_reason_key": _disabled_key(wall_reason),
        "active_finish_tick": wq["active_finish_tick"], "queued_jobs": int(wq["queued_jobs"]),
        "earliest_start_tick": int(wq["earliest_start_tick"]), "queue_free": bool(wq["queue_free"]),
        "can_enqueue": bool(wq["can_enqueue"]), "completion_tick": int(wall_completion),
        "completes_before_attack": bool(wall_before), "defense_delta": int(wall_delta),
        "effect": {"wall_level_to": int(wall_level) + 1, "defense_delta": int(wall_delta)},
    }

    # --- TRAIN (a real +5 militia batch, one job): cost scales with amount, duration is the batch base ---
    max_train_q = _max_train_queue_len(world)
    tq = _queue_info(vv, tick, active_key=None, queue_key="train_queue", max_len=max_train_q)
    batch = int(_TRAIN_BATCH_AMOUNT)
    train_pv = preview_train(vv, unit="militia", amount=batch)
    batch_cost = dict(train_pv.get("cost") or {})
    batch_dur = max(1, int(train_pv.get("duration_ticks") or 1))
    batch_affordable = _can_afford(resources, batch_cost)
    affordable_amount = batch if batch_affordable else 0
    train_completion = int(tq["earliest_start_tick"]) + batch_dur
    train_before = (train_completion <= arrive) and affordable_amount >= batch
    train_delta = int(affordable_amount) * dr.unit_defense("militia") if train_before else 0
    train_reason = dr.train_disabled_reason(vv, unit="militia", amount=batch, cost=batch_cost,
                                            max_train_queue_len=max_train_q)
    train_enabled = train_reason is None
    training = {
        "action": "TRAIN", "unit": "militia", "amount": batch, "cost": batch_cost,
        "affordable_amount": int(affordable_amount), "duration_ticks": int(batch_dur),
        "enabled": bool(train_enabled), "disabled_reason_key": _disabled_key(train_reason),
        "active_finish_tick": tq["active_finish_tick"], "queued_jobs": int(tq["queued_jobs"]),
        "earliest_start_tick": int(tq["earliest_start_tick"]), "queue_free": bool(tq["queue_free"]),
        "can_enqueue": bool(tq["can_enqueue"]), "completion_tick": int(train_completion),
        "completes_before_attack": bool(train_before), "defense_delta": int(train_delta),
        "effect": {"militia_added": int(affordable_amount) if train_before else 0,
                   "defense_delta": int(train_delta)},
    }

    # --- recommend only an EXECUTABLE (command-accepted) + TIMELY action ---
    if patrol_available:
        reco, reason = "patrol", "defense.reco.patrol_cancels"
    elif def_power >= atk_strength:
        reco, reason = "brace", "defense.reco.already_strong"
    elif wall_enabled and wall_before and wall_delta > 0:
        reco, reason = "fortify", "defense.reco.wall_in_time"
    elif train_enabled and train_before and affordable_amount > 0:
        reco, reason = "train", "defense.reco.train_in_time"
    else:
        reco, reason = "brace", "defense.reco.too_late"

    committed = None
    if pv and workdir is not None:
        vid, vv = pv
        committed = _committed_defense_action(
            vv, tick=int(tick), arrive_tick=int(arrive),
            strike_created_tick=int(pl.get("created_tick") or 0),
            retaliation_id=str(pl.get("retaliation_id") or ""),
            workdir=workdir, village_id=str(vid),
        )
    phase = "warning"
    if int(eta) <= 2:
        phase = "imminent"
    elif committed:
        phase = "completed" if str(committed.get("status") or "") == "completed" else "accepted"

    return {
        "schema": "defense_decision_v2",
        "retaliation_id": str(pl.get("retaliation_id") or ""),
        "arrive_tick": int(arrive), "eta_ticks": int(eta),
        "cancel_deadline_tick": int(deadline), "can_cancel": bool(can_cancel),
        "current_threat": int(cur_threat),
        "attacker_estimate": {"troops": troops, "strength": int(atk_strength)},
        "current_defense": {"defenders": defenders, "wall_level": int(wall_level),
                            "defense_power": int(def_power), "resources": resources},
        "patrol": patrol,
        "wall": wall,
        "training": training,
        "recommended_action": reco, "reason_key": reason,
        "committed": committed,
        "lifecycle": {"phase": phase, "retaliation_id": str(pl.get("retaliation_id") or ""),
                      "committed_kind": (committed or {}).get("kind")},
    }


def _player_village(villages: Dict[str, Any], player_id: str) -> Optional[tuple]:
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    owned = [(str(vid), vv) for vid, vv in vmap.items()
             if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id)]
    owned.sort(key=lambda t: t[0])
    return owned[0] if owned else None


def _progress_for(villages: Dict[str, Any], owners: Dict[str, Any], player_id: str) -> Optional[Dict[str, Any]]:
    pv = _player_village(villages, player_id)
    if not pv:
        return None
    vid, vv = pv
    bld = vv.get("buildings") if isinstance(vv.get("buildings"), dict) else {}
    hq = bld.get("hq") if isinstance(bld.get("hq"), dict) else {}
    hq_level = int(hq.get("level") or 1) if isinstance(hq, dict) else 1
    owned_tiles = sum(1 for _k, ov in (owners or {}).items() if str(ov) == str(player_id))
    return {"village_id": str(vid), "village_x": int(vv.get("x") or 0), "village_y": int(vv.get("y") or 0),
            "hq_level": hq_level, "owned_tiles": owned_tiles}


def tick_step(world: Dict[str, Any], players: Dict[str, Any], villages: Dict[str, Any], *,
              tick: int, owners: Optional[Dict[str, Any]] = None, workdir: Any = None) -> Dict[str, Any]:
    """Scheduling decision only (NOT resolution — the due-event cursor resolves). Returns the list of
    RETALIATION_RESOLVE events the tick loop should emit into the queue. The per-player cap is checked
    against the EVENT QUEUE (via load_pending, which also reconciles the mirror), so it holds even if
    the mirror was lost/restarted. Backward-compat no-op on worlds with neither threat nor pending."""
    _th = world.get("threat")
    _has_threat = isinstance(_th, dict) and isinstance(_th.get("by_player"), dict) and bool(_th.get("by_player"))
    _has_ret = isinstance(world.get("retaliation"), dict) and bool((world.get("retaliation") or {}).get("pending"))
    if not _has_threat and not _has_ret:
        return {"events": [], "scheduled": []}
    # queue is authority: reconcile the mirror from events.jsonl before deciding.
    auth = load_pending(workdir, world, tick) if workdir is not None else dict((world.get("retaliation") or {}).get("pending") or {})
    bp = _threat(world)
    p = _params(world)
    events: List[Dict[str, Any]] = []
    scheduled: List[str] = []
    for pid in sorted(bp.keys()):
        if int(bp.get(pid) or 0) < int(p["retaliation_threshold"]):
            continue
        # per-player cap from the QUEUE-derived authority (not just the mirror)
        if str(pid) in auth:
            continue
        progress = _progress_for(villages, owners or {}, pid)
        if progress is None:
            continue
        plan = compute_retaliation_plan(world, player_id=pid, tick=tick, progress=progress)
        if plan:
            ev = schedule_retaliation(world, plan)
            auth[str(pid)] = {"retaliation_id": str(plan["id"]), "arrive_tick": int(plan["arrive_tick"])}
            events.append(ev)
            scheduled.append(str(plan["id"]))
    return {"events": events, "scheduled": scheduled}
