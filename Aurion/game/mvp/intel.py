from __future__ import annotations

from typing import Any, Dict


def decay_intel(report: Dict[str, Any], *, tick: int, decay_ticks: int = 50) -> Dict[str, Any]:
    """Mark intel as stale after decay_ticks."""
    out = dict(report) if isinstance(report, dict) else {}
    rep_tick = int(out.get("tick") or out.get("resolve_tick") or 0)
    if int(tick) - int(rep_tick) >= int(decay_ticks):
        out["stale"] = True
    else:
        out["stale"] = False
    return out


def filter_intel_payload(payload: Dict[str, Any], *, allow_poi: bool) -> Dict[str, Any]:
    """Remove POI details unless explicitly allowed."""
    out = dict(payload) if isinstance(payload, dict) else {}
    if not allow_poi and "poi" in out:
        out["poi"] = None
    return out
