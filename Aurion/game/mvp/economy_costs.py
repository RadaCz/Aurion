from __future__ import annotations

"""Deterministic economy helpers (Travian-like).

Kept intentionally simple for beta: integer-only math, no floats.
"""

from typing import Dict

# Entry-cost multiplier applied to the level-1 BASE below. Owner-tunable (feel); flagged for
# playtest. 8x turns the trivial 2-8/resource entries into a real ~30-90s income decision
# against a lowered starting stock, without changing the 1.75x compound curve shape.
_ENTRY_COST_SCALE = 8


def _pow_ratio_int(base: int, num: int, den: int, exp: int) -> int:
    """Return base * (num/den)**exp as an int using integer arithmetic (floor)."""
    v = int(base)
    for _ in range(int(exp)):
        v = (v * int(num)) // int(den)
    return int(v)


def build_cost(building: str, level_to: int) -> Dict[str, int]:
    """Return deterministic build cost for a given building at target level."""
    lvl = max(1, int(level_to))
    b = str(building)
    # Base costs for level 1 (kept low to match beta resource rates).
    BASE: Dict[str, Dict[str, int]] = {
        "lumberyard": {"wood": 4, "clay": 2, "iron": 2, "food": 1},
        "clay_pit": {"wood": 2, "clay": 4, "iron": 2, "food": 1},
        "iron_mine": {"wood": 2, "clay": 2, "iron": 4, "food": 1},
        # Food producers must never require food to build, or a first-session
        # player at food=0 has no reachable recovery (see P0-3 dead-end).
        "crop_field": {"wood": 2, "clay": 2, "iron": 2, "food": 0},
        "farm": {"wood": 2, "clay": 2, "iron": 1, "food": 0},
        "barracks": {"wood": 4, "clay": 4, "iron": 3, "food": 2},
        "scout_hut": {"wood": 3, "clay": 3, "iron": 2, "food": 1},
        "hq": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
        "warehouse": {"wood": 5, "clay": 5, "iron": 3, "food": 1},
        "granary": {"wood": 4, "clay": 4, "iron": 2, "food": 1},
        "watchtower": {"wood": 5, "clay": 3, "iron": 3, "food": 1},
        "academy": {"wood": 6, "clay": 4, "iron": 6, "food": 2},
        "market_hall": {"wood": 5, "clay": 5, "iron": 5, "food": 2},
        "smelter": {"wood": 6, "clay": 4, "iron": 8, "food": 2},
        "tannery": {"wood": 6, "clay": 6, "iron": 4, "food": 3},
        "wall": {"wood": 4, "clay": 6, "iron": 2, "food": 1},
        "workshop": {"wood": 6, "clay": 4, "iron": 4, "food": 2},
        "market": {"wood": 5, "clay": 5, "iron": 5, "food": 2},
        "rally_point": {"wood": 4, "clay": 3, "iron": 3, "food": 2},
        "mafia_hq": {"wood": 6, "clay": 6, "iron": 4, "food": 2},
        "research_lab": {"wood": 6, "clay": 4, "iron": 6, "food": 2},
        "library": {"wood": 5, "clay": 3, "iron": 5, "food": 2},
        "forge": {"wood": 4, "clay": 4, "iron": 6, "food": 2},
        # armory removed 2026-07-14: catalog-CUT in commit a886b82; leaving
        # a dead BASE entry would let build_cost("armory") silently return a
        # cost for a building that no code path can construct.
    }
    base = BASE.get(b) or {"wood": 3, "clay": 3, "iron": 3, "food": 2}
    # 2026-07-23 economy-stakes rebase (owner): entry costs were 2-8/resource against a
    # ~450-550 starting stock, so the whole first hour bought everything with no wait and no
    # trade-off — the "no stake" flatness. Scale the base up so an early building is a real
    # ~30-90s income decision. Food stays 0 for food producers (P0-3 dead-end guard).
    scale = _ENTRY_COST_SCALE
    base = {k: (int(v) * scale if k != "food" or int(v) > 0 else int(v)) for k, v in base.items()}
    exp = max(0, lvl - 1)
    # 2026-07-13 Round 3 friction rebase: 1.6x → 1.75x per level. Owner's
    # Round-3 finding said the L1→L8 curve existed but was trivial — 175/100
    # gives farm wood L10 = 2 * 1.75^9 = ~171 (was ~53 at 1.6^9). See
    # DECISIONS.md 'Build cost + duration curve rebase' and
    # test_build_curve_friction_v1 for the guard.
    out: Dict[str, int] = {}
    for k in ("wood", "clay", "iron", "food"):
        out[k] = max(0, _pow_ratio_int(int(base.get(k, 0) or 0), 175, 100, exp))
    return out


def build_duration_ticks(level_to: int, *, build_speed_mult: float = 1.0) -> int:
    """Return deterministic build duration in ticks."""
    lvl = max(1, int(level_to))
    # 2026-07-13 Round 3 friction rebase: `3 + lvl` was ~4-13 ticks (12-40s
    # real time) — too flat. `3 + lvl*2` gives Lv1=5 (kept short for
    # fresh-guest tempo), Lv5=13, Lv10=23. See DECISIONS.md 'Build cost +
    # duration curve rebase' and test_build_curve_friction_v1.
    dur = int(3 + lvl * 2)
    # Scale by ruleset build speed using integer math to avoid float nondeterminism.
    mult = float(build_speed_mult or 1.0)
    if mult <= 0:
        mult = 1.0
    # Represent multiplier as milli-units.
    m = max(1, int(round(mult * 1000.0)))
    # ceil(dur / mult) == ceil(dur*1000 / m)
    return max(1, int((dur * 1000 + m - 1) // m))
