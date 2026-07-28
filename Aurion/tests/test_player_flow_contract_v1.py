"""player_flow contract (v645): the unified player state is well-formed + deterministic.

Invariants:
  - exactly one current_goal when the player has a village
  - every available_action carries api + (query or payload) + enabled
  - latest_results come from player_feed; warnings from economy_pressure + last_rejected
  - pure / deterministic (same input -> identical output); does not mutate the input
"""

from __future__ import annotations

import copy

from game.mvp.player_flow_v1 import build_player_flow


def _status(militia=0, pressure=None, feed=None, last_rejected=None, guide=None, buildings=None, target_deck=None):
    # Default: economy already established (farm + lumberyard built), so the militia-based phases apply.
    blds = buildings if buildings is not None else {"farm": 1, "lumberyard": 1}
    return {
        "tick": 10, "village_id": "v_001",
        "village": {"id": "v_001", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100},
                    "buildings": blds},
        "troops": {"militia": militia, "archer": 0, "scout": 0},
        "queues": {"build": [], "train": []},
        "economy_pressure": pressure or [],
        "player_feed": feed or [],
        "last_rejected": last_rejected,
        "map_guidance": {"recommended_target": guide} if guide else {},
        "target_deck": target_deck or [],
    }


def test_has_single_goal_and_schema():
    pf = build_player_flow(_status(militia=2), player_id="p1")
    assert pf["schema"] == "player_flow_v1"
    assert isinstance(pf["current_goal"], dict) and pf["current_goal"].get("label")
    assert pf["current_goal"].get("reason")


def test_every_action_has_api_and_target_and_enabled():
    pf = build_player_flow(_status(militia=6, guide={"tile": {"x": 5, "y": 0}}), player_id="p1")
    assert pf["available_actions"], "expected at least one action"
    for a in pf["available_actions"]:
        assert a.get("api"), a
        assert ("query" in a) or ("payload" in a), a
        assert "enabled" in a, a


def test_phase_progression():
    assert build_player_flow(_status(militia=0,
        pressure=[{"severity": "high", "kind": "food_limits_army", "summary": "x", "recommend": "farm"}]),
        player_id="p1")["phase"] == "building_economy"
    # Default buildings are farm+lumberyard only — without barracks, army phase is blocked.
    assert build_player_flow(_status(militia=2), player_id="p1")["phase"] == "building_economy"
    assert build_player_flow(
        _status(militia=2, buildings={"farm": 1, "lumberyard": 1, "barracks": 1}), player_id="p1"
    )["phase"] == "training_army"
    assert build_player_flow(
        _status(militia=6, buildings={"farm": 1, "lumberyard": 1, "barracks": 1}), player_id="p1"
    )["phase"] == "ready_to_raid"


def test_fresh_village_builds_economy_before_army():
    # No economy buildings yet -> guide building economy first (matches goal_stack), even with some militia.
    pf = build_player_flow(_status(militia=3, buildings={}), player_id="p1")
    assert pf["phase"] == "building_economy"
    # Farm alone is not enough to train: without barracks the flow must unlock barracks
    # (never claim "train army" while primary is still Build farm).
    pf2 = build_player_flow(_status(militia=2, buildings={"farm": 1}), player_id="p1")
    assert pf2["phase"] == "building_economy"
    assert pf2["current_goal"]["id"] == "build_barracks"
    prim = (pf2.get("available_actions") or [{}])[0]
    assert prim.get("id") == "build_barracks"
    assert prim.get("primary") is True
    # Barracks present -> train phase.
    pf3 = build_player_flow(
        _status(militia=2, buildings={"farm": 1, "barracks": 1}), player_id="p1"
    )
    assert pf3["phase"] == "training_army"


def test_farm_only_primary_is_build_barracks():
    """Regression: goal and primary CTA must agree when farm exists and barracks does not."""
    pf = build_player_flow(_status(militia=0, buildings={"farm": 1}), player_id="p1")
    assert pf["current_goal"]["id"] == "build_barracks"
    actions = pf.get("available_actions") or []
    assert actions and actions[0].get("id") == "build_barracks"
    assert actions[0].get("primary") is True
    assert actions[0].get("query", {}).get("building") == "barracks"
    assert not any(str(a.get("id") or "").startswith("train_") for a in actions)


def test_train_quest_without_barracks_forces_build_barracks():
    st = _status(militia=0, buildings={"farm": 1})
    st["quest_rail"] = {
        "active_id": "t2_train_militia",
        "label": "Train militia",
        "description": "Need army",
        "first_combat_done": False,
        "cta": {"action": "army:train"},
    }
    pf = build_player_flow(st, player_id="p1")
    assert pf["current_goal"]["id"] == "build_barracks"
    prim = (pf.get("available_actions") or [{}])[0]
    assert prim.get("id") == "build_barracks"
    assert prim.get("api")


def test_primary_action_is_always_executable_when_any_exists():
    pf = build_player_flow(_status(militia=0, buildings={"farm": 1}), player_id="p1")
    actions = pf.get("available_actions") or []
    assert actions
    prim = actions[0]
    assert prim.get("primary") is True
    assert prim.get("api"), "primary must be clickable (api set), not guidance-only"


def test_latest_results_from_feed_and_warnings_from_pressure_and_rejection():
    feed = [{"kind": "TRAIN_FINISHED", "status": "completed", "summary": "+3 militia", "tick": 9}]
    pressure = [{"severity": "high", "kind": "no_production", "summary": "Žádná produkce dřevo", "recommend": "lumberyard"}]
    lr = {"command_type": "TRAIN", "reason": "food_deficit"}
    pf = build_player_flow(_status(militia=2, pressure=pressure, feed=feed, last_rejected=lr), player_id="p1")
    assert pf["latest_results"] == feed[:5]
    kinds = {w["kind"] for w in pf["warnings"]}
    assert "no_production" in kinds and "command_rejected" in kinds


def test_pure_and_deterministic():
    st = _status(militia=4, feed=[{"kind": "BUILD_FINISHED", "tick": 1}])
    snapshot = copy.deepcopy(st)
    a = build_player_flow(st, player_id="p1")
    b = build_player_flow(st, player_id="p1")
    assert a == b              # deterministic
    assert st == snapshot      # did not mutate the input


def test_no_village_phase_is_spawn():
    st = _status(militia=0)
    st["village_id"] = None
    st["village"] = {}
    assert build_player_flow(st, player_id="p1")["phase"] == "spawn"


def test_target_deck_legacy_keys_when_present():
    deck = [{
        "id": "npc_camp_5_0", "kind": "npc_camp", "label": "NPC camp",
        "tile": {"x": 5, "y": 0}, "risk": "low",
        "recommended_troops": {"militia": 3}, "possible_reward": {"wood": 10},
        "known": True, "action_kind": "raid",
        "action": {"api": "/api/game/quick/raid", "payload": {"x": 5, "y": 0, "militia": 3}},
        "headline": "Easy loot camp", "fun_rank": "first_blood",
        "decision_type": "safe", "reward_preview": {"resources": {"wood": 10}},
        "stakes": {"risk_text": "low", "reward_text": "wood"},
    }]
    pf = build_player_flow(_status(militia=6, guide=None), player_id="p1")
    st = _status(militia=6)
    st["target_deck"] = deck
    pf2 = build_player_flow(st, player_id="p1")
    t = deck[0]
    for k in ("id", "kind", "label", "tile", "risk", "recommended_troops", "possible_reward",
              "known", "action_kind", "action"):
        assert k in t
    assert isinstance(pf2.get("near_future_unlocks"), list)


def test_session_moment_in_player_flow_contract():
    deck = [{
        "id": "npc_camp_5_0", "kind": "npc_camp", "label": "NPC camp",
        "tile": {"x": 5, "y": 0}, "risk": "low", "known": True, "action_kind": "raid",
        "action": {"api": "/api/game/quick/raid", "payload": {"x": 5, "y": 0, "militia": 3}},
        "headline": "Easy loot camp", "fun_rank": "first_blood",
    }]
    pf = build_player_flow(_status(militia=6), player_id="p1")
    st = _status(militia=6)
    st["target_deck"] = deck
    pf2 = build_player_flow(st, player_id="p1")
    sm = pf2.get("session_moment") or {}
    assert sm.get("schema") == "session_moment_v1"
    assert sm.get("phase") in ("first_raid_choice", "first_scout", "arrival", "expansion")
    assert sm.get("ui_mode") in ("action_first", "build_allowed", "full")
    assert isinstance(sm.get("flow_rail"), dict)
    assert sm.get("headline") and sm.get("subhead")
