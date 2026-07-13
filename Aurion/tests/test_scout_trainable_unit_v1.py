"""Scout is a unit you train and pay for (slice 1).

Final design numbers (owner-approved): a scout costs 30 wood + 20 food, trains in
2 ticks, keeps its stats (hp6/atk1/def1), barracks-gated. This locks the cost
SSOT (unit_economy.unit_train_cost) the TRAIN handler deducts from — the
precondition for scouting to cost something.
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp.unit_economy import unit_train_cost, unit_train_duration


def test_scout_costs_30_wood_20_food_per_unit():
    assert unit_train_cost("scout") == {"wood": 30, "clay": 0, "iron": 0, "food": 20}


def test_scout_cost_scales_with_amount():
    assert unit_train_cost("scout", amount=3) == {"wood": 90, "clay": 0, "iron": 0, "food": 60}
    assert unit_train_cost("scout", amount=5) == {"wood": 150, "clay": 0, "iron": 0, "food": 100}


def test_scout_trains_in_two_ticks():
    assert unit_train_duration("scout") == 2


def test_other_units_unchanged():
    # 2026-07-13 friction rebase: militia + archer costs bumped (owner
    # played Round 3, said militia was effectively free next to +3/tick).
    # See DECISIONS.md 'Unit-cost friction' + test_unit_cost_friction_v1.
    assert unit_train_cost("militia") == {"wood": 2, "clay": 2, "iron": 1, "food": 1}
    assert unit_train_cost("archer") == {"wood": 4, "clay": 2, "iron": 3, "food": 1}
