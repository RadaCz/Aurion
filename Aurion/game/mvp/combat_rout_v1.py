"""Combat rout — a broken army flees before it is wiped out (B1).

Pure + deterministic (no wall-clock, no RNG). Owner-approved balance change
(2026-07-08): morale now erodes faster than HP, so a side taking heavy damage
breaks (morale < 25) and routs — the fight ends early and its survivors escape —
instead of always grinding to annihilation.

Why the factor: HP loss per phase is the raw damage; morale loss is
`damage * MORALE_LOSS_HP_FACTOR / hp_max`. With the old factor of 50, morale
fell at half HP's rate, so HP always hit 0 first (rout unreachable). At 120,
a side that has taken ~5/8 of its max HP as damage breaks (morale 25) with the
rest of the army still alive — steep enough that rout precedes annihilation,
shallow enough that even fights still ride to MAX_PHASES. Feel: flag for playtest.
"""

from __future__ import annotations

ROUT_MORALE_THRESHOLD = 25
MORALE_LOSS_HP_FACTOR = 120


def is_routed(morale: int) -> bool:
    """A side is routed once its morale falls below the threshold."""
    try:
        return int(morale) < ROUT_MORALE_THRESHOLD
    except (TypeError, ValueError):
        return False


def phase_morale_loss(damage: int, hp_max: int, morale_mult_milli: int = 1000) -> int:
    """Deterministic morale lost from one phase's damage (pure integer math).

    Mirrors the previous shape (`(damage * F // hp_max) * mult // 1000`) with the
    steeper factor so that a losing side can actually break before it dies.
    """
    hp_max_i = max(1, int(hp_max))
    base = (int(damage) * MORALE_LOSS_HP_FACTOR) // hp_max_i
    return max(0, base * int(morale_mult_milli) // 1000)
