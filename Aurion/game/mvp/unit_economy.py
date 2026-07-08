"""v699 — SSOT unit train costs and duration (shared by tick_runner and UI preview)."""

from __future__ import annotations

import math
from typing import Dict

_UNIT_COST_PER: Dict[str, Dict[str, int]] = {
    "militia": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
    "archer": {"wood": 2, "clay": 1, "iron": 1, "food": 1},
    # A scout is a real unit you pay for and risk on the map (owner-approved).
    "scout": {"wood": 30, "clay": 0, "iron": 0, "food": 20},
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


def unit_train_duration(unit: str, *, amount: int = 1, train_speed_mult: float = 1.0) -> int:
    _ = max(1, int(amount))
    u = str(unit or "militia")
    base = int(_UNIT_BASE_DURATION.get(u) or 2)
    mult = float(train_speed_mult or 1.0)
    if mult <= 0:
        mult = 1.0
    return _div_int_ceil(base, mult)
