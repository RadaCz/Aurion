"""F20 first conflict: named threats + honest outmatched guidance.

The first enemy must read as a place with a name, and an already-scouted camp
that outmatches the player must say TRAIN (not "scout to reveal" — a lie the
playtest audit caught live).
"""

from __future__ import annotations

import pytest

from game.mvp.army_mission_v1 import build_army_mission
from game.mvp.target_deck_v1 import build_target_deck, threat_name_for

pytestmark = [pytest.mark.product, pytest.mark.determinism]

_CAMP = {"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0,
         "troops": {"militia": 40, "archer": 5}}


def _deck_outmatched():
    # Scouted camp, strong defenders, tiny player army -> the outmatched branch.
    return build_target_deck(
        candidates=[dict(_CAMP)], player_militia=3,
        scouted_xy={"5,0"}, home_xy=(0, 0),
    )


def test_threat_name_is_deterministic_and_named():
    a = threat_name_for("npc_camp_5_0", "npc_camp")
    b = threat_name_for("npc_camp_5_0", "npc_camp")
    assert a and a == b, "same id must always give the same name"
    other = threat_name_for("npc_camp_9_9", "npc_camp")
    assert other, "every npc camp gets a name"
    assert threat_name_for("rival_village_0_0", "rival_village") == "", "rivals keep player names"


def test_deck_entry_carries_threat_name_and_action_reason():
    deck = _deck_outmatched()
    t = deck[0]
    assert t["kind"] == "npc_camp"
    assert str(t.get("threat_name") or ""), "npc camp entry must be named"
    assert t["action_kind"] == "scout"
    assert t.get("action_reason") == "outmatched", f"honest reason missing: {t.get('action_reason')}"
    # "Train more" needs a target number that actually reopens the raid gate.
    assert int(t.get("militia_needed") or 0) > 3, f"militia_needed must exceed current army: {t.get('militia_needed')}"
    # The headline must not claim the camp is unknown — it IS scouted.
    assert "scout first" not in str(t.get("headline") or "")


def test_army_mission_outmatched_recommends_train_not_scout():
    deck = _deck_outmatched()
    status = {"target_deck": deck, "troops": {"militia": 3, "archer": 0}, "squad_gear": {}}
    mission = build_army_mission(status=status, x=5, y=0, militia=3, archer=0)
    d = mission["decision"]
    assert d["readiness"] == "reinforce", f"outmatched must say reinforce, got {d}"
    assert d["primary_action"] == "train", f"primary action must be train, got {d}"


def test_ready_target_still_recommends_raid():
    deck = build_target_deck(
        candidates=[{"id": "npc_village_1", "owner_id": "npc_1", "x": 2, "y": 1,
                     "troops": {"militia": 1}}],
        player_militia=10, scouted_xy={"2,1"}, home_xy=(0, 0),
    )
    t = deck[0]
    assert t["action_kind"] == "raid"
    assert t.get("action_reason") == "ready"
