"""Per-unit battle state for the replay (B2).

Pure + deterministic. The resolver runs on aggregate HP pools; this derives an
individual-unit view (each unit's HP + alive/dead) from a side's pool fraction —
the front ranks fall first, the rear ranks survive, mirroring how losses are
taken. Additive: it sits beside the existing aggregate snapshot, the combat core
is untouched.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

_LEGACY_ORDER = ("militia", "archer", "scout")


def _canon_order(start: Dict[str, int]) -> List[str]:
    """Deterministic unit order (legacy units first, then the rest sorted) —
    the same front-to-back order in which casualties are counted."""
    order = [u for u in _LEGACY_ORDER if u in start]
    order += [u for u in sorted(start.keys()) if u not in _LEGACY_ORDER]
    return order


def per_unit_detail(start: Dict[str, int], unit_hp: Dict[str, int],
                    pool_hp: int, pool_hp_max: int) -> List[Dict[str, Any]]:
    """Individual units with hp/hp_max/alive, derived from the pool fraction.

    Front ranks fall first: HP is filled from the back, so the rear units keep
    full HP, one boundary unit is wounded, and the front units are dead (hp 0).
    """
    slots: List[Tuple[str, int]] = []
    for u in _canon_order(start):
        hp_per = max(1, int(unit_hp.get(u, 1)))
        for _ in range(max(0, int(start.get(u, 0)))):
            slots.append((u, hp_per))
    raw_max = sum(hp for _, hp in slots)
    if raw_max <= 0:
        return []
    raw_cur = (raw_max * max(0, int(pool_hp))) // max(1, int(pool_hp_max))
    assign = [0] * len(slots)
    remaining = int(raw_cur)
    for i in range(len(slots) - 1, -1, -1):
        give = min(slots[i][1], max(0, remaining))
        assign[i] = give
        remaining -= give
    return [
        {"unit": slots[i][0], "hp": int(assign[i]), "hp_max": int(slots[i][1]), "alive": assign[i] > 0}
        for i in range(len(slots))
    ]
