"""Target deck fog gate (v648): unscouted candidates must not leak exact defense + must say scout."""

import json

from game.mvp.target_deck_v1 import build_target_deck


def test_unscouted_candidate_no_defense_leak_and_recommends_scout():
    deck = build_target_deck(
        candidates=[{"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0,
                     "troops": {"militia": 99, "archer": 7}}],
        player_militia=10, scouted_xy=set(), home_xy=(0, 0),
    )
    t = deck[0]
    assert t["action_kind"] == "scout"
    blob = json.dumps(t["recommended_troops"]) + json.dumps(t.get("possible_reward", {}))
    assert "99" not in blob and "7" not in blob


def test_recommends_scout_before_raid_for_unknown_target():
    deck = build_target_deck(
        candidates=[{"id": "rv", "owner_id": "guest_x", "x": 3, "y": 3}],  # no troops, unscouted
        player_militia=10, scouted_xy=set(), home_xy=(0, 0),
    )
    assert deck[0]["action_kind"] == "scout"
