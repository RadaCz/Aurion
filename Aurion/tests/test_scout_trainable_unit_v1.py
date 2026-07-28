"""Scout is a unit you train and pay for (slice 1).

Current design (owner A6 balance sanity 2026-07-28, supersedes the earlier 30W/20F
number): scout costs 4W 2C 1I 2F per unit (total 9 — a mild premium over militia
at 6, recon > frontline, but not the 8× inversion the earlier value was). Trains
in 2 ticks, keeps its stats (hp6/atk1/def1), barracks-gated. This locks the cost
SSOT (unit_economy.unit_train_cost) the TRAIN handler deducts from.

The earlier "30W + 20F" made scout 8× militia cost while it had 60% HP, 50%
attack, 40% combat power, and no speed advantage — strictly worse in every
dimension except map fog. A6 fixed both the cost and the speed (1000 -> 1200).
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp.unit_economy import unit_train_cost, unit_train_duration


def test_scout_costs_a6_mild_premium_over_militia_per_unit():
    # A6: 4W 2C 1I 2F = 9 total; militia = 6 (2W 2C 1I 1F). Scout is a mild
    # premium reflecting recon specialization, no longer a soldier-column price.
    assert unit_train_cost("scout") == {"wood": 4, "clay": 2, "iron": 1, "food": 2}


def test_scout_cost_scales_with_amount():
    assert unit_train_cost("scout", amount=3) == {"wood": 12, "clay": 6, "iron": 3, "food": 6}
    assert unit_train_cost("scout", amount=5) == {"wood": 20, "clay": 10, "iron": 5, "food": 10}


def test_scout_trains_in_two_ticks():
    assert unit_train_duration("scout") == 2


def test_other_units_unchanged():
    # 2026-07-13 friction rebase: militia + archer costs bumped (owner
    # played Round 3, said militia was effectively free next to +3/tick).
    # See DECISIONS.md 'Unit-cost friction' + test_unit_cost_friction_v1.
    assert unit_train_cost("militia") == {"wood": 2, "clay": 2, "iron": 1, "food": 1}
    assert unit_train_cost("archer") == {"wood": 4, "clay": 2, "iron": 3, "food": 1}
