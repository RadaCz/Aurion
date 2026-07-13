"""Unit-cost friction close (2026-07-13 Round 3, Track A1).

Owner played and found: militia is free (unit_economy.py:9 `0/0/0/0`), so
next to +3/tick production it is effectively free. Archer 2/1/1/1 is
trivial. Choice friction absent — players click all-of-everything.

DECISIONS.md 'Unit-cost friction rebase' logs the numbers + reasoning:
militia moves 0/0/0/0 → 2/2/1/1 (cheap townsfolk, but non-zero); archer
moves 2/1/1/1 → 4/2/3/1 (wood-dominant Travian archer analog, meaningful
step from militia); scout stays 30/0/0/20 (already tuned).

These tests codify the new numbers so a future edit that silently reverts
them fails a guard.
"""

from __future__ import annotations

from game.mvp.unit_economy import unit_train_cost


def test_militia_cost_meaningful_v1() -> None:
    cost = unit_train_cost("militia")
    assert cost == {"wood": 2, "clay": 2, "iron": 1, "food": 1}, cost
    assert sum(cost.values()) > 0, "militia must not be free — friction rebase"


def test_militia_cost_scales_with_amount_v1() -> None:
    assert unit_train_cost("militia", amount=5) == {"wood": 10, "clay": 10, "iron": 5, "food": 5}


def test_archer_cost_wood_dominant_v1() -> None:
    cost = unit_train_cost("archer")
    assert cost == {"wood": 4, "clay": 2, "iron": 3, "food": 1}, cost
    assert cost["wood"] >= cost["iron"] >= cost["food"], (
        "archer must remain wood-dominant per Travian analog"
    )


def test_archer_is_more_expensive_than_militia_v1() -> None:
    m = sum(unit_train_cost("militia").values())
    a = sum(unit_train_cost("archer").values())
    assert a > m, f"archer cost ({a}) must exceed militia cost ({m})"


def test_scout_unchanged_v1() -> None:
    # Owner-approved scout tuning stays.
    assert unit_train_cost("scout") == {"wood": 30, "clay": 0, "iron": 0, "food": 20}
