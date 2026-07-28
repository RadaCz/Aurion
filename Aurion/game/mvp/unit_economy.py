"""v699 — SSOT unit train costs and duration (shared by tick_runner and UI preview)."""

from __future__ import annotations

import math
from typing import Dict

_UNIT_COST_PER: Dict[str, Dict[str, int]] = {
    # 2026-07-13 Round 3 friction rebase (DECISIONS.md 'Unit-cost friction'):
    # militia was 0/0/0/0 → next to +3/tick production it was effectively
    # free and killed choice. Bumped to cheap-but-non-zero (~1 tick of
    # production). Archer 2/1/1/1 → 4/2/3/1 keeps wood-dominant Travian
    # analog with meaningful step from militia.
    "militia": {"wood": 2, "clay": 2, "iron": 1, "food": 1},
    "archer": {"wood": 4, "clay": 2, "iron": 3, "food": 1},
    # 2026-07-28 A6 balance sanity — scout was 30W 0C 0I 20F (total 50), so
    # 8× militia (6) despite 60% hp / 50% attack / 40% combat power. Recon-
    # only utility at a soldier-column price = strictly worse in every
    # dimension EXCEPT map fog. Rebased to a mild premium over militia
    # (recon > frontline, but not 5×): 4W 2C 1I 2F = 9 total.
    "scout": {"wood": 4, "clay": 2, "iron": 1, "food": 2},
}

_UNIT_BASE_DURATION: Dict[str, int] = {
    "militia": 2,
    "archer": 3,
    "scout": 2,
}


def _div_int_ceil(x: int, div: float) -> int:
    d = float(div or 1.0)
    if d <= 0:
        d = 1.0
    return max(1, int(math.ceil(float(x) / d)))


def unit_train_cost(unit: str, *, amount: int = 1) -> Dict[str, int]:
    u = str(unit or "militia")
    base = _UNIT_COST_PER.get(u) or _UNIT_COST_PER["militia"]
    n = max(1, int(amount))
    return {k: int(v) * n for k, v in base.items()}


_TRAIN_WAVE_SIZE = 5  # units per base-duration wave (matches the Army UI's +5 batch button)


def unit_train_duration(unit: str, *, amount: int = 1, train_speed_mult: float = 1.0) -> int:
    # Duration scales with batch size in waves of _TRAIN_WAVE_SIZE: a bigger army is a bigger
    # time investment, so mass instant-training (100 militia in one base tick) no longer
    # trivialises the raid loop. Early builds (<=5) stay one base wave so onboarding tempo is
    # unchanged; 100 militia now costs 20 waves. amount=1..5 keeps the base-duration contract.
    n = max(1, int(amount))
    waves = (n + _TRAIN_WAVE_SIZE - 1) // _TRAIN_WAVE_SIZE  # ceil(n / wave)
    u = str(unit or "militia")
    base = int(_UNIT_BASE_DURATION.get(u) or 2)
    mult = float(train_speed_mult or 1.0)
    if mult <= 0:
        mult = 1.0
    return _div_int_ceil(base * waves, mult)
