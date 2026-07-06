from __future__ import annotations

from typing import Any, Dict, List


def _safe_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        return int(default)


def generate_replay(attack_event: Dict[str, Any], seed: str) -> Dict[str, Any]:
    """Generate a deterministic battle replay artifact (v0/v1 compatible).

    The engine passes an "attack_event" that already contains deterministic
    resolution. This function formats it into a replay with a simple timeline.
    """
    schema = str(attack_event.get("schema") or "attack_event_v0")
    battle_id = attack_event.get("battle_id") or attack_event.get("id")
    tick_resolved = attack_event.get("tick_resolved")

    # Legacy payload shape (attack_event_v0)
    if schema == "attack_event_v0":
        result = attack_event.get("result") or {}
        return {
            "schema": "battle_replay_v0",
            "version": "v0",
            "seed": str(seed),
            "battle_id": battle_id,
            "tick_resolved": tick_resolved,
            "steps": [
                {"t": 0, "action": "engage"},
                {"t": 1, "action": "resolve"},
            ],
            "result": result,
        }

    # MVP2 payload shape (attack_event_v1)
    inputs = attack_event.get("inputs") or {}
    rounds = attack_event.get("rounds") or []
    outcome = attack_event.get("outcome") or {}

    steps: List[Dict[str, Any]] = []
    steps.append({
        "t": 0,
        "action": "depart",
        "sent_tick": inputs.get("sent_tick"),
        "arrive_tick": inputs.get("arrive_tick"),
        "travel_ticks": inputs.get("travel_ticks"),
        "distance": inputs.get("distance"),
    })
    steps.append({
        "t": 1,
        "action": "engage",
        "wall_level": inputs.get("wall_level"),
        "defense_bonus_from_wall": inputs.get("defense_bonus_from_wall"),
    })

    # Round timeline
    t = 2
    for r in rounds:
        if not isinstance(r, dict):
            continue
        steps.append({
            "t": t,
            "action": "round",
            "round": r.get("round"),
            "attacker_deals": r.get("attacker_deals"),
            "defender_deals": r.get("defender_deals"),
            "atk_hp_after": r.get("atk_hp_after"),
            "def_hp_after": r.get("def_hp_after"),
        })
        t += 1

    steps.append({
        "t": t,
        "action": "resolve",
        "winner": outcome.get("winner"),
        "reason": outcome.get("reason"),
        "losses": outcome.get("losses"),
        "loot": outcome.get("loot"),
        "attack_total": outcome.get("attack_total"),
        "defense_total": outcome.get("defense_total"),
    })

    return {
        "schema": "battle_replay_v1",
        "version": "v1",
        "seed": str(seed),
        "battle_id": battle_id,
        "tick_resolved": tick_resolved,
        "event": attack_event,
        "steps": steps,
    }
