"""player_flow v658: goal stack, never-empty actions (anti-idle), raid action from the real target deck.

Fixes the correctness bug where the raid action targeted the map_guidance tile (often an unexplored
EXPEDITION tile the backend would reject). The raid/scout action now comes from the fog-safe target
deck, so available_actions never contains an action the backend would immediately reject.
"""

from __future__ import annotations

from game.mvp.player_flow_v1 import build_player_flow


def _status(militia=0, target_deck=None, guide=None, build_q=None, pressure=None):
    return {
        "tick": 10, "village_id": "v_001",
        "village": {"id": "v_001", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}},
        "troops": {"militia": militia},
        "queues": {"build": build_q or [], "train": []},
        "economy_pressure": pressure or [],
        "player_feed": [],
        "map_guidance": {"recommended_target": guide} if guide else {},
        "target_deck": target_deck or [],
    }


def test_goal_stack_present():
    pf = build_player_flow(_status(militia=2), player_id="p1")
    assert isinstance(pf["goal_stack"], list) and len(pf["goal_stack"]) >= 5
    assert "raid_weak_camp" in pf["goal_stack"]


def test_available_actions_never_empty_with_enabled_when_player_exists():
    for mil in (0, 2, 6, 20):
        pf = build_player_flow(_status(militia=mil), player_id="p1")
        assert pf["available_actions"], f"empty actions at militia={mil}"
        assert any(a.get("enabled") is not False for a in pf["available_actions"]), f"no enabled action at militia={mil}"


def test_raid_action_comes_from_target_deck_not_guidance():
    deck = [{
        "action_kind": "raid", "tile": {"x": 5, "y": 0},
        "action": {"api": "/api/game/quick/raid", "payload": {"x": 5, "y": 0, "militia": 3}},
    }]
    pf = build_player_flow(_status(militia=6, target_deck=deck), player_id="p1")
    raid = next((a for a in pf["available_actions"] if a["id"].startswith("target_raid")), None)
    assert raid is not None
    assert raid["api"] == "/api/game/quick/raid"
    assert raid["payload"] == {"x": 5, "y": 0, "militia": 3}  # exact server payload, not invented


def test_unscouted_deck_offers_scout_not_raid():
    deck = [{
        "action_kind": "scout", "tile": {"x": 5, "y": 0},
        "action": {"api": "/api/game/quick/scout", "payload": {"x": 5, "y": 0}},
    }]
    pf = build_player_flow(_status(militia=6, target_deck=deck), player_id="p1")
    assert any(a["id"] == "target_scout" for a in pf["available_actions"])
    assert not any(a["id"].startswith("target_raid") for a in pf["available_actions"])


def test_disabled_action_carries_reason():
    # All actions disabled is not normally reachable (build is always enabled), but if a disabled
    # action is present it must carry an explicit reason (never a silent dead-end).
    pf = build_player_flow(_status(militia=2), player_id="p1")
    for a in pf["available_actions"]:
        if a.get("enabled") is False:
            assert a.get("reason"), a


def test_claim_reward_never_truncated_when_claimable():
    st = _status(militia=2)
    st["quest_rail"] = {
        "claimable": [{"id": "t2_build_farm", "label": "Postav farmu", "reward": {"food": 50, "wood": 20}}],
        "label": "Postav warehouse",
        "active_id": "t2_build_warehouse",
    }
    st["target_deck"] = [
        {"action_kind": "scout", "tile": {"x": 1, "y": 0},
         "action": {"api": "/api/game/quick/scout", "payload": {"x": 1, "y": 0}}},
    ]
    pf = build_player_flow(st, player_id="p1")
    assert any(a.get("id") == "claim_reward" for a in pf["available_actions"]), pf["available_actions"]
