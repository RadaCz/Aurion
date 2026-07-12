"""Regression lock: a raid win with hero_xp_gain surfaces in the report body
and the combat_outcome_v1 dict, not just silently in heroes.json.

Written alongside player_feed_v1._build_combat_outcome's hero_xp_gain
wiring (not failing-first for this specific integration point -- the core
grant mechanism in raid_win_hero_xp_v1.py WAS failing-first; this test
locks the presentation half so a future edit can't silently drop the line).
"""

from __future__ import annotations

import pytest

from game.mvp.player_feed_v1 import _build_combat_outcome

pytestmark = [pytest.mark.product]


def test_hero_xp_gain_appears_in_body_and_top_level_field():
    r = {"winner": "attacker", "loot": {"wood": 12}, "hero_xp_gain": 5,
         "attacker_losses": {}, "survivors": {"militia": 3}}
    out = _build_combat_outcome(r, pid="p1", won=True, lost=False)
    assert out["hero_xp_gain"] == 5
    assert "+5 commander XP" in out["body"]


def test_no_hero_xp_gain_omits_the_line():
    r = {"winner": "attacker", "loot": {"wood": 12}, "attacker_losses": {}, "survivors": {}}
    out = _build_combat_outcome(r, pid="p1", won=True, lost=False)
    assert out["hero_xp_gain"] == 0
    assert "commander XP" not in out["body"]
