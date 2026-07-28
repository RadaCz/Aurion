"""A6 (solo-core brief 2026-07-28) — unit cost sanity: no gross inversions.

Owner playtest gate flagged Scout at 30W + 20F (total 50) vs Militia at 6 —
recon 8× a soldier despite 60% HP / 50% attack / 40% combat power / same speed.
Rebased Scout to 4W 2C 1I 2F (total 9) + speed 1000 → 1200 (recon > frontline,
but not the 5-8× inversion). This test locks the sanity band so a future
"just tune this number" doesn't reintroduce the same class of bug.

Deterministic: pure config read (unit_economy + units_v1.json).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp.unit_economy import unit_train_cost, unit_train_duration


def _cost_total(unit: str) -> int:
    return sum(int(v) for v in unit_train_cost(unit).values())


def test_scout_cost_within_a6_band_v1() -> None:
    militia = _cost_total("militia")  # 6
    scout = _cost_total("scout")
    # A6 owner target: scout is a mild premium over militia (recon > frontline
    # is fine), but not a soldier-column price. Cap the ratio at 2× militia.
    assert scout >= militia, f"scout ({scout}) cannot be cheaper than militia ({militia})"
    assert scout <= 2 * militia, (
        f"A6 FAIL: scout cost {scout} > 2x militia {militia} — recon at soldier-column "
        f"price is the pre-A6 inversion class (scout was 30W/20F = 50 = 8x militia)."
    )
    # And no single resource may spike (the pre-A6 issue was 30 wood + 20 food).
    for k, v in unit_train_cost("scout").items():
        assert int(v) <= 10, f"A6 FAIL: scout {k}={v} spikes above the 10-per-resource sanity cap"


def test_scout_speed_faster_than_frontline_v1() -> None:
    """A6: scout must be faster than militia/archer — it is the recon role."""
    units_p = Path(__file__).resolve().parents[1] / "game" / "content" / "units" / "units_v1.json"
    units = json.loads(units_p.read_text(encoding="utf-8"))["units"]
    def _speed(u: str) -> int:
        return int((units[u].get("base_stats_milli") or {}).get("speed") or 0)
    ms, aS, sc = _speed("militia"), _speed("archer"), _speed("scout")
    assert sc > ms and sc > aS, (
        f"A6 FAIL: scout speed ({sc}) must exceed militia ({ms}) and archer ({aS}) — recon can't be as slow as frontline."
    )


def test_scout_trains_no_slower_than_frontline_v1() -> None:
    """A6: scout duration ≤ militia duration (recon can't be slower to field)."""
    assert unit_train_duration("scout") <= unit_train_duration("militia")


def test_no_core_unit_costs_a_soldier_column_v1() -> None:
    """A6 sanity guard: no core-tier unit costs more than 2× another core-tier unit.

    Bounds the whole class of "unit X strictly worse than Y at N× the price".
    Tier-1+ specialised units are exempt (their power scales too)."""
    core_totals = {u: _cost_total(u) for u in ("militia", "archer", "scout")}
    lo = min(core_totals.values())
    hi = max(core_totals.values())
    assert hi <= 2 * lo, (
        f"A6 FAIL: core unit cost spread {hi}/{lo} = {hi/lo:.1f}x — max 2x allowed. Costs: {core_totals}"
    )
