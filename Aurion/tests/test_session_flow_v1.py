"""session_flow_v1: deterministic first-session phase transitions."""

from __future__ import annotations

import copy

from game.mvp.player_flow_v1 import build_player_flow
from game.mvp.session_flow_v1 import build_session_moment


def _state(*, militia=0, feed=None, target_deck=None, first_combat_done=False, dungeon=None):
    return {
        "village_id": "v_001",
        "village": {"id": "v_001", "buildings": {"farm": 1, "lumberyard": 1}},
        "troops": {"militia": militia},
        "target_deck": target_deck or [],
        "quest_rail": {"first_combat_done": first_combat_done},
        "dungeon_suggestion": dungeon,
    }


def _deck_scout(x=5, y=0):
    return [{
        "known": False, "action_kind": "scout", "risk": "unknown",
        "tile": {"x": x, "y": y},
        "action": {"api": "/api/game/quick/scout", "payload": {"x": x, "y": y}},
    }]


def _deck_raid(x=5, y=0):
    return [{
        "known": True, "action_kind": "raid", "risk": "low", "fun_rank": "first_blood",
        "tile": {"x": x, "y": y},
        "action": {"api": "/api/game/quick/raid", "payload": {"x": x, "y": y, "militia": 3}},
    }]


def test_schema_and_deterministic():
    st = _state(militia=6, target_deck=_deck_scout())
    a = build_session_moment(st, [], tick=10)
    b = build_session_moment(st, [], tick=10)
    assert a == b
    assert a["schema"] == "session_moment_v1"
    assert a["phase"] in ("arrival", "first_scout", "first_raid_choice", "first_victory", "expansion")


def test_phase_arrival_to_scout_to_raid():
    assert build_session_moment(_state(militia=0), [], tick=1)["phase"] == "arrival"
    sm = build_session_moment(_state(militia=6, target_deck=_deck_scout()), [], tick=5)
    assert sm["phase"] == "first_scout"
    assert sm["ui_mode"] == "action_first"
    sm2 = build_session_moment(_state(militia=6, target_deck=_deck_raid()), [], tick=6)
    assert sm2["phase"] == "first_raid_choice"
    assert sm2["flow_rail"]["active_index"] == 1


def test_phase_first_victory_and_expansion():
    feed = [{"kind": "RAID_RESULT", "status": "completed",
             "combat_outcome": {"verdict": "Victory"}}]
    sm = build_session_moment(_state(militia=6, target_deck=_deck_raid()), feed, tick=20)
    assert sm["phase"] == "first_victory"
    assert sm["ui_mode"] == "build_allowed"
    sm2 = build_session_moment(
        _state(militia=8, target_deck=_deck_raid(), first_combat_done=True), feed, tick=30)
    assert sm2["phase"] == "expansion"
    assert sm2["ui_mode"] == "full"


def test_depth_tease_dungeon_after_scout_phase():
    sm = build_session_moment(
        _state(militia=6, target_deck=_deck_scout(), dungeon={"x": 3, "y": 4}),
        [{"kind": "SCOUT_RESULT", "status": "completed"}],
        tick=8,
    )
    assert sm["phase"] == "first_scout"
    dt = sm.get("depth_tease") or {}
    assert dt.get("id") == "dungeon_rumor"
    assert "3" in str(dt.get("hint") or "")


def test_player_flow_includes_session_moment():
    st = {
        "tick": 10, "village_id": "v_001",
        "village": {"id": "v_001", "resources": {"wood": 100}, "buildings": {"farm": 1, "lumberyard": 1}},
        "troops": {"militia": 6},
        "queues": {"build": [], "train": []},
        "economy_pressure": [],
        "player_feed": [],
        "target_deck": _deck_raid(),
    }
    pf = build_player_flow(st, player_id="p1")
    sm = pf.get("session_moment") or {}
    assert sm.get("schema") == "session_moment_v1"
    assert sm.get("headline")
    assert sm.get("flow_rail")


def test_pure_input_not_mutated():
    st = _state(militia=3, target_deck=_deck_scout())
    snap = copy.deepcopy(st)
    feed = [{"kind": "SCOUT_RESULT"}]
    build_session_moment(st, feed, tick=3)
    assert st == snap
