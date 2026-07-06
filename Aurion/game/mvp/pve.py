from __future__ import annotations

"""Deterministic PvE helpers.

MVP goal: keep the game playable even when PvP is disabled in a ruleset.
No randomness: outcomes are derived from stable hashes.
"""

import hashlib
from typing import Any, Dict


def expedition_outcome(
    world: Dict[str, Any],
    player_id: str,
    tick: int,
    *,
    scout_hut_level: int = 0,
    loot_mult: float = 1.0,
) -> Dict[str, Any]:
    """Return a deterministic expedition outcome.

    The outcome depends on player_id, epoch_id and tick.
    """
    seed = f"{player_id}|{int(world.get('epoch_id', 1) or 1)}|{int(tick)}".encode("utf-8")
    h = hashlib.sha256(seed).hexdigest()
    roll = int(h[:8], 16) % 100

    # Progression (MVP): scout_hut increases the chance of better outcomes.
    # Deterministic: no randomness, only transforms the hash-derived roll.
    lvl = max(0, int(scout_hut_level or 0))
    bonus = min(25, lvl * 5)  # up to -25 roll points
    eff = max(0, roll - bonus)

    # Loot multiplier (ruleset-controlled). Safety clamp is handled in rulesets.get_ruleset().
    m = max(0.1, float(loot_mult or 1.0))

    def _amt(x: int) -> int:
        return max(1, int(round(int(x) * m)))

    # Simple loot table (deterministic).
    # With scout_hut, the player is less likely to hit ENCOUNTER and more likely to get iron.
    if eff < 55:
        return {"type": "LOOT", "wood": _amt(10)}
    if eff < 85:
        # Game uses clay (not stone). Keep payload semantic simple for now.
        return {"type": "LOOT", "clay": _amt(8)}
    if eff < 95:
        return {"type": "LOOT", "iron": _amt(6)}
    return {"type": "ENCOUNTER", "loss_pct": 0.05}
