"""Mafia surface v1 — pending shadow ops for play.html attention rail (read-only)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

_SCHEMA = "mafia_surface_v1"

_OP_LABEL = {
    "EXTORT": "Extort",
    "SABOTAGE": "Sabotage",
    "INFILTRATE": "Infiltrate",
}


def _suggest_target_village(
    villages_doc: Optional[Dict[str, Any]],
    player_id: str,
    own_village_id: str = "",
) -> str:
    """First rival village id for shadow-op CTAs (deterministic sort)."""
    vs = villages_doc.get("villages") if isinstance(villages_doc, dict) else {}
    if not isinstance(vs, dict):
        return ""
    pid = str(player_id or "")
    own = str(own_village_id or "")
    for vid in sorted(vs.keys(), key=lambda x: str(x)):
        vv = vs.get(vid)
        if not isinstance(vv, dict):
            continue
        if str(vv.get("owner_id") or "") == pid:
            continue
        if own and str(vid) == own:
            continue
        return str(vid)
    return ""


def build_mafia_surface(
    *,
    world: Optional[Dict[str, Any]] = None,
    player_id: str = "",
    tick: int = 0,
    village_buildings: Optional[Dict[str, int]] = None,
    villages_doc: Optional[Dict[str, Any]] = None,
    own_village_id: str = "",
) -> Dict[str, Any]:
    """Project active mafia ops for the current player (no mechanics)."""
    w = world if isinstance(world, dict) else {}
    blds = village_buildings if isinstance(village_buildings, dict) else {}
    has_hq = int(blds.get("mafia_hq") or 0) >= 1
    pid = str(player_id or "")
    now = int(tick or 0)

    active: List[Dict[str, Any]] = []
    ops = w.get("mafia_ops")
    if isinstance(ops, list) and pid:
        for op in ops:
            if not isinstance(op, dict):
                continue
            if str(op.get("player_id") or "") != pid:
                continue
            if str(op.get("status") or "") != "PENDING":
                continue
            resolve = int(op.get("resolve_tick") or 0)
            if resolve <= now:
                continue
            op_type = str(op.get("type") or "").upper()
            active.append({
                "op_id": str(op.get("op_id") or ""),
                "type": op_type,
                "label": _OP_LABEL.get(op_type, op_type or "Shadow op"),
                "label_key": f"mafia.op.{op_type.lower()}" if op_type else "",
                "target_village_id": str(op.get("target_village_id") or ""),
                "resolve_tick": resolve,
                "ticks_left": max(0, resolve - now),
            })

    active.sort(key=lambda x: (int(x.get("resolve_tick") or 0), str(x.get("op_id") or "")))

    headline = ""
    if active:
        headline = active[0].get("label") or "Shadow op"

    branch_choices: List[Dict[str, Any]] = []
    if not active:
        for op_type in ("EXTORT", "SABOTAGE", "INFILTRATE"):
            branch_choices.append({
                "type": op_type,
                "label_key": f"mafia.op.{op_type.lower()}",
                "available": has_hq,
            })

    suggested_target = _suggest_target_village(villages_doc, pid, own_village_id)

    return {
        "schema": _SCHEMA,
        "has_hq": has_hq,
        "active_ops": active[:4],
        "branch_choices": branch_choices,
        "headline": headline,
        "suggested_target_village_id": suggested_target,
        "visible": bool(active) or bool(branch_choices),
    }
