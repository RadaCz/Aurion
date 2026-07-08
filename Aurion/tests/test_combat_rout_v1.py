"""Morale break and rout (B1).

A side whose morale falls below 25 breaks and flees: the battle ends early with
reason MORALE_ROUT and the routed side keeps survivors (it is NOT annihilated).
Deterministic. Even fights still ride to MAX_PHASES (rout does not over-trigger).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp import combat_rout_v1 as rout
from game.mvp.battle_v1 import resolve_battle_v1
from game.mvp.tick_runner import init_workdir


# --- pure module -------------------------------------------------------------

def test_rout_threshold():
    assert rout.ROUT_MORALE_THRESHOLD == 25
    assert rout.is_routed(24) is True
    assert rout.is_routed(25) is False
    assert rout.is_routed(100) is False


def test_morale_loss_is_steeper_than_the_old_half_rate():
    # old model lost morale at factor 50; the new one must lose more for the
    # same damage so a losing side can break before it dies.
    old = (30 * 50) // 100
    new = rout.phase_morale_loss(30, 100)
    assert new > old
    # deterministic
    assert rout.phase_morale_loss(30, 100) == new


# --- integration: rout with survivors ---------------------------------------

def _battle(atk_militia, def_militia):
    wd = Path(tempfile.mkdtemp())
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    state = {
        "villages": {"villages": {
            "vA": {"owner_id": "pA", "x": 0, "y": 0, "troops": {"militia": atk_militia}},
            "vB": {"owner_id": "pB", "x": 1, "y": 0, "troops": {"militia": def_militia}},
        }},
        "players": {"players": {"pA": {}, "pB": {}}},
    }
    cmd = {"type": "ATTACK", "player_id": "pA",
           "payload": {"from_village_id": "vA", "to_village_id": "vB", "troops": {"militia": atk_militia}}}
    res, replay = resolve_battle_v1(state, cmd, {}, workdir=str(wd))
    outcome = replay.get("outcome") or res.get("outcome") or {}
    return outcome, replay


def test_a_losing_side_routs_with_survivors():
    # There must exist a matchup where the loser breaks (MORALE_ROUT) yet keeps
    # survivors — impossible when morale only reaches 0 at annihilation.
    found = None
    for atk in range(6, 20):
        outcome, replay = _battle(atk, 5)
        if str(outcome.get("reason")) != "MORALE_ROUT":
            continue
        losses = outcome.get("losses") or {}
        # the routed side is the loser; it must have kept some troops (survivors)
        loser = "defender" if str(outcome.get("winner")) == "attacker" else "attacker"
        start = atk if loser == "attacker" else 5
        lost = sum(int(v) for v in (losses.get(loser) or {}).values())
        if lost < start:
            found = (atk, lost, start)
            break
    assert found is not None, "expected a MORALE_ROUT that leaves survivors (army flees, not wiped)"


def test_rout_is_deterministic():
    a = _battle(12, 5)[0]
    b = _battle(12, 5)[0]
    assert a == b


def test_even_fight_does_not_rout():
    outcome, _ = _battle(3, 3)
    assert str(outcome.get("reason")) == "MAX_PHASES", "even fights must not trigger a rout"
