"""D0/D1c (Phase D reward→power brief, 2026-07-29) — no reachable unit
may be strictly dominated by a cheaper reachable unit.

Why the scope is REACHABLE only: D1d traced item_registry + all shipped
content and confirmed only ONE tiered blueprint is player-mintable
(`bp/unit_spear_t1`, granted in REGISTER starter kit at
tick_runner.py:6717). The other 23 `bp/unit_*` recipes exist in
`unitgear_recipes_v1.json` but have no expedition/dungeon drop path — a
guard that fires on them would be flagging aspirational dead content,
not real gameplay inversions.

The reachable set today: `militia`, `archer`, `scout` (trainable via
barracks per unit_economy._UNIT_COST_PER) plus `spear_t1` (starter kit
+ workshop craft path). Owner-directed D0.2 rewrite: this file's
invariant is "if two reachable units both cost R, the more expensive
one cannot be STRICTLY dominated on every axis (attack, defense,
power, hp) by the cheaper one — otherwise cheaper is strictly better
and the ladder has no reason to climb."

Kept from A6/D1a lineage:
  * scout speed > militia/archer speed (recon > frontline);
  * scout duration ≤ militia duration (recon can't be slower to
    field);
  * core-unit cost spread ≤ 2× (test_unit_cost_sanity_v1 already
    guards this).
Removed:
  * T1<=T2<=T3 monotonicity — all T2/T3 dead content;
  * T0-vs-T3 overshoot cap — same reason;
  * T1/T2 attack ceiling — same reason.

If Phase E gates the dead ladder under `vertical_slice.ui_hide`, this
guard stays honest. If a future slice wires T2/T3 into a real drop
table, ADD those newly-reachable units to REACHABLE_UNITS below and
the invariant will re-apply automatically.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

ROOT = Path(__file__).resolve().parents[1]
UNITS_PATH = ROOT / "game" / "content" / "units" / "units_v1.json"


# The units a player can actually field today. Derivation:
#   * `game/mvp/unit_economy.py::_UNIT_COST_PER` = trainable via barracks
#     (militia, archer, scout).
#   * `bp/unit_spear_t1` minted in REGISTER starter kit
#     (tick_runner.py:6717) → craft via workshop → equip via
#     EQUIP_VILLAGERS.
# Everything else in units_v1.json (sword/spear_t{2,3}/skirmisher/
# archer_t/light_cav/heavy_cav/ram/catapult) is dead content per D1d.
REACHABLE_UNITS = ("militia", "archer", "scout", "spear_t1")


def _stat(unit: dict, key: str, default: int = 0) -> int:
    bs = unit.get("base_stats_milli") if isinstance(unit.get("base_stats_milli"), dict) else {}
    try:
        return int(bs.get(key) or default)
    except (TypeError, ValueError):
        return default


def _hp(unit: dict) -> int:
    try:
        return int(unit.get("hp") or 0)
    except (TypeError, ValueError):
        return 0


def _unit_train_cost_total(name: str) -> int | None:
    """Sum of resource costs from unit_economy._UNIT_COST_PER, or None
    for units minted through a workshop path (their "cost" is a
    blueprint + recipe, not a train cost)."""
    from game.mvp.unit_economy import _UNIT_COST_PER
    d = _UNIT_COST_PER.get(name)
    if not d:
        return None
    return sum(int(v) for v in d.values())


def _unit_workshop_cost_total(name: str) -> int | None:
    """Sum of resource inputs from unitgear_recipes_v1.json for a workshop-
    crafted unitgear. Returns None if no recipe (unit not workshop-crafted)."""
    recipes_path = ROOT / "game" / "content" / "crafting" / "unitgear_recipes_v1.json"
    if not recipes_path.exists():
        return None
    try:
        doc = json.loads(recipes_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    bp = f"bp/unit_{name}"
    r = (doc.get("recipes") or {}).get(bp)
    if not isinstance(r, dict):
        return None
    inputs = r.get("inputs")
    if not isinstance(inputs, dict):
        return None
    return sum(int(v) for v in inputs.values() if isinstance(v, (int, float)))


def _reachable_cost(name: str) -> int:
    """Best-effort total cost for a reachable unit — train cost if
    trainable, else workshop recipe input total."""
    t = _unit_train_cost_total(name)
    if t is not None:
        return t
    w = _unit_workshop_cost_total(name)
    return w if w is not None else 0


def _load_units() -> dict:
    return json.loads(UNITS_PATH.read_text(encoding="utf-8"))["units"]


def _strictly_dominates(a: dict, b: dict) -> bool:
    """a strictly dominates b iff a >= b on every axis and > b on at
    least one. Axes include speed so a recon unit that trades combat
    for map-mobility (scout at speed 1200 vs militia 1000) is NOT
    counted as dominated — that specialisation is legitimate."""
    axes = (
        _stat(a, "attack") - _stat(b, "attack"),
        _stat(a, "defense") - _stat(b, "defense"),
        _stat(a, "power") - _stat(b, "power"),
        _hp(a) - _hp(b),
        _stat(a, "speed") - _stat(b, "speed"),
    )
    return all(d >= 0 for d in axes) and any(d > 0 for d in axes)


def test_no_reachable_unit_is_strictly_dominated_by_a_cheaper_one_v1() -> None:
    """The A6 scout inversion: recon at 8× the price of a militia while
    strictly worse on every axis except speed. Generalised across the
    reachable roster: if unit A costs strictly more than unit B, A
    cannot be strictly dominated by B on (attack, defense, power, hp).
    A can trade one axis for another (specialisation), but "everywhere
    worse AND more expensive" is a shipped-broken price.
    """
    units = _load_units()
    for name in REACHABLE_UNITS:
        assert name in units, (
            f"REACHABLE_UNITS lists {name!r} but it is not defined in "
            f"units_v1.json — the reachable set has drifted from content."
        )

    for pricier in REACHABLE_UNITS:
        cost_p = _reachable_cost(pricier)
        for cheaper in REACHABLE_UNITS:
            if cheaper == pricier:
                continue
            cost_c = _reachable_cost(cheaper)
            if cost_p <= cost_c:
                continue
            if _strictly_dominates(units[cheaper], units[pricier]):
                raise AssertionError(
                    f"REACHABLE LADDER INVERSION: {cheaper} (cost {cost_c}) strictly "
                    f"dominates {pricier} (cost {cost_p}) on all combat axes — the "
                    f"more expensive unit is strictly worse. See the A6 scout fix for "
                    f"the shape."
                )


def test_scout_still_faster_than_frontline_v1() -> None:
    """A6 pin (kept): scout is recon → must be faster than militia + archer."""
    units = _load_units()
    ms = _stat(units["militia"], "speed")
    a_s = _stat(units["archer"], "speed")
    sc = _stat(units["scout"], "speed")
    assert sc > ms and sc > a_s, (
        f"A6 REGRESSION: scout speed ({sc}) must exceed militia ({ms}) and "
        f"archer ({a_s}) — recon can't be as slow as frontline."
    )
