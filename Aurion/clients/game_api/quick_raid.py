"""Raid troop resolution for /api/game/quick/raid (kept OUT of service.py per its size contract).

Before: quick/raid always sent a single militia — far too weak for a real combat loop. Now the
player's WHOLE available militia is committed by default, and the UI may request a specific count
(body {"militia": N}); the request is clamped to what the village actually has (always >= 1 so the
ATTACK is well-formed; the engine still resolves/loss-checks the battle).
"""

from __future__ import annotations

from typing import Any, Dict


# Units a raid can commit (scouts are recon, not committed to a raid by default).
_RAID_UNITS = ("militia", "archer")


def _avail(troops: Dict[str, Any], unit: str) -> int:
    try:
        return int((troops or {}).get(unit) or 0)
    except (TypeError, ValueError):
        return 0


def resolve_raid_militia(from_village: Dict[str, Any], body: Dict[str, Any]) -> int:
    """Return the militia count to commit to a raid: requested (clamped to available) or ALL available."""
    troops = from_village.get("troops") if isinstance(from_village, dict) else {}
    avail = _avail(troops, "militia")
    req = body.get("militia") if isinstance(body, dict) else None
    if isinstance(req, bool):  # guard: bool is an int subclass
        req = None
    if isinstance(req, int) and req > 0 and avail > 0:
        return max(1, min(req, avail))
    # Default: send the whole militia (min 1 so the command is valid even with an empty garrison).
    return avail if avail > 0 else 1


def resolve_raid_troops(from_village: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, int]:
    """Return the multi-unit troop package to commit (v650).

    Per unit: a requested positive count is clamped to what the village has; otherwise the WHOLE
    garrison of that unit is sent. A real raid uses your army (militia + archers), not one unit. If the
    garrison is empty the command is still well-formed ({militia:1}) so the engine resolves+rejects it.
    """
    troops = from_village.get("troops") if isinstance(from_village, dict) else {}
    out: Dict[str, int] = {}
    for unit in _RAID_UNITS:
        avail = _avail(troops, unit)
        req = body.get(unit) if isinstance(body, dict) else None
        if isinstance(req, bool):
            req = None
        if isinstance(req, int) and req > 0 and avail > 0:
            n = max(0, min(req, avail))
        else:
            n = avail  # default: whole garrison of this unit
        if n > 0:
            out[unit] = n
    if not out:
        out = {"militia": 1}  # well-formed command even with an empty garrison (engine will reject)
    return out
