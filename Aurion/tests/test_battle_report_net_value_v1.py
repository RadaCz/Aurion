"""Polish Fáze 2 — battle report net value ("vyplatilo se to?").

net_value = loot value − replacement cost of lost units, both denominated in
the same resource basket (wood/clay/iron/food) via the SSOT unit_train_cost
table. No invented weights — this is presentation-only (does not touch reward
truth) and grounded entirely in real game numbers.
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp.player_feed_v1 import _build_combat_outcome
from game.mvp.unit_economy import unit_train_cost


def test_net_value_profitable_raid():
    r = {
        "to": "npc_camp_1",
        "loot": {"wood": 20, "clay": 10, "iron": 5, "food": 0},
        "attacker_losses": {"archer": 1},
        "survivors": {"militia": 4},
    }
    co = _build_combat_outcome(r, pid="p1", won=True, lost=False)
    archer_cost = sum(unit_train_cost("archer", amount=1).values())
    assert co["net_value"] == 35 - archer_cost
    assert co["net_value"] > 0


def test_net_value_costly_defeat():
    r = {
        "to": "npc_camp_2",
        "loot": {"wood": 2, "clay": 0, "iron": 0, "food": 0},
        "attacker_losses": {"archer": 3},
        "survivors": {},
    }
    co = _build_combat_outcome(r, pid="p1", won=False, lost=True)
    archer_cost_3 = sum(unit_train_cost("archer", amount=3).values())
    assert co["net_value"] == 2 - archer_cost_3
    assert co["net_value"] < 0


def test_net_value_free_units_cost_nothing():
    # militia is a genuinely free unit in this economy (unit_train_cost == 0) —
    # losing militia must not fabricate a cost.
    r = {"to": "t", "loot": {"wood": 5, "clay": 0, "iron": 0, "food": 0},
         "attacker_losses": {"militia": 10}, "survivors": {}}
    co = _build_combat_outcome(r, pid="p1", won=True, lost=False)
    assert co["net_value"] == 5


def test_net_value_present_with_zero_loot_and_no_losses():
    r = {"to": "t", "loot": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
         "attacker_losses": {}, "survivors": {"militia": 5}}
    co = _build_combat_outcome(r, pid="p1", won=True, lost=False)
    assert co["net_value"] == 0
