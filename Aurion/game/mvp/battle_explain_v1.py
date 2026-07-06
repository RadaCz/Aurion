"""Battle replay explanation (v1).

Purpose
-------
Provide a deterministic, compact "why" narrative for a battle replay.

This module is SSOT for explain outputs. It MUST be deterministic and must not
read wall-clock time or randomness.

Input
-----
`battle_replay` is expected to be a dict produced by existing combat code.

Output
------
{
  "schema": "battle_explain_v1",
  "summary": { ... },
  "key_moments": [ ... ],
}
"""

from __future__ import annotations

from typing import Any, Dict, List


def _int0(v: Any) -> int:
    try:
        return int(v or 0)
    except (ValueError, TypeError):
        return 0


def _safe_str(v: Any) -> str:
    return str(v) if v is not None else ""


def explain_battle_replay(battle_replay: Any) -> Dict[str, Any]:
    """Return deterministic explanation for a battle replay."""
    if not isinstance(battle_replay, dict):
        return {"schema": "battle_explain_v1", "summary": {"ok": False, "reason": "bad_replay"}, "key_moments": []}

    # Generic fields (best-effort: tolerate schema drift).
    winner = _safe_str(battle_replay.get("winner") or battle_replay.get("summary", {}).get("winner"))
    reason = _safe_str(battle_replay.get("reason") or battle_replay.get("summary", {}).get("reason"))
    rounds = _int0(battle_replay.get("rounds") or battle_replay.get("phases") or battle_replay.get("steps"))
    atk0 = battle_replay.get("attacker") if isinstance(battle_replay.get("attacker"), dict) else {}
    def0 = battle_replay.get("defender") if isinstance(battle_replay.get("defender"), dict) else {}

    # Try to extract simple power signals.
    atk_power = _int0((atk0.get("power") if isinstance(atk0, dict) else None) or battle_replay.get("attack_total"))
    def_power = _int0((def0.get("power") if isinstance(def0, dict) else None) or battle_replay.get("defense_total"))
    wall_bonus = _int0(battle_replay.get("defense_bonus_from_wall") or battle_replay.get("wall_bonus"))

    # Key moments: pick up to 5 stable markers from any "events" list.
    moments: List[Dict[str, Any]] = []
    evs = battle_replay.get("events")
    if isinstance(evs, list):
        for e in evs:
            if not isinstance(e, dict):
                continue
            et = _safe_str(e.get("type") or e.get("event") or "")
            if not et:
                continue
            moments.append({
                "type": et,
                "round": _int0(e.get("round") or e.get("phase") or 0),
                "detail": {k: e[k] for k in sorted(e.keys()) if k not in ("type", "event")},
            })
            if len(moments) >= 5:
                break

    summary: Dict[str, Any] = {
        "ok": True,
        "winner": winner or "UNKNOWN",
        "reason": reason or "",
        "rounds": int(rounds),
        "attack_power": int(atk_power),
        "defense_power": int(def_power),
        "wall_bonus": int(wall_bonus),
    }

    # Deterministic narrative hints.
    hints: List[str] = []
    if int(wall_bonus) > 0:
        hints.append("wall_bonus")
    if int(atk_power) > int(def_power) and (winner.upper() == "ATTACKER"):
        hints.append("attack_power_advantage")
    if int(def_power) >= int(atk_power) and (winner.upper() == "DEFENDER"):
        hints.append("defense_power_advantage")
    if reason:
        hints.append(f"reason:{reason}")
    summary["hints"] = hints

    return {"schema": "battle_explain_v1", "summary": summary, "key_moments": moments}
