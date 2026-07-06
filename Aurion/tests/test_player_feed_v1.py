"""Unified player feed (Blok 641): truthful completion-aware projection.

Pure-function tests over synthetic events + reports so coverage doesn't depend on a live world.
The feed must: tag completed vs failed; use the COMPLETION amount (not the request); attribute by
player_id OR owned village_id OR attacker_id; be newest-first; and exclude other players' events.
"""

from __future__ import annotations

from game.mvp.player_feed_v1 import build_player_feed


def _ev(t, payload, tick, eid):
    return {"type": t, "payload": payload, "execute_tick": tick, "id": eid}


def _feed(events, reports=None, pid="p1", owned=("v_001",)):
    return build_player_feed(events=events, reports_recent=reports or [],
                             player_id=pid, owned_village_ids=list(owned), limit=15)


def test_build_train_scout_reject_are_projected():
    events = [
        _ev("BUILD_FINISHED", {"building": "farm", "level_to": 1, "village_id": "v_001"}, 5, "e1"),
        _ev("TRAIN_COMPLETE", {"amount": 3, "unit": "militia", "village_id": "v_001"}, 7, "e2"),
        _ev("SCOUT_REPORT", {"to_x": 2, "to_y": 0, "terrain_type": "plains",
                              "occupied_by": "npc_village_0", "player_id": "p1"}, 9, "e3"),
        _ev("COMMAND_REJECTED", {"command_type": "TRAIN", "reason": "food_deficit",
                                 "human_hint": "Nemáš dost jídla.", "player_id": "p1"}, 11, "e4"),
    ]
    feed = _feed(events)
    by = {it["kind"]: it for it in feed}
    assert by["BUILD_FINISHED"]["status"] == "completed" and "farm" in by["BUILD_FINISHED"]["summary"]
    assert by["TRAIN_FINISHED"]["status"] == "completed" and "+3 militia" in by["TRAIN_FINISHED"]["summary"]
    assert by["SCOUT_RESULT"]["status"] == "completed" and "(2,0)" in by["SCOUT_RESULT"]["summary"]
    assert by["COMMAND_REJECTED"]["status"] == "failed" and "Nemáš dost jídla" in by["COMMAND_REJECTED"]["summary"]
    # newest first
    assert [it["tick"] for it in feed] == sorted([it["tick"] for it in feed], reverse=True)


def test_train_amount_is_the_completed_amount_not_requested():
    # Player asked for 5 but only 1 was trained -> the COMPLETION event carries amount=1 (truth).
    events = [_ev("TRAIN_COMPLETE", {"amount": 1, "unit": "militia", "village_id": "v_001"}, 4, "t1")]
    feed = _feed(events)
    assert feed and "+1 militia" in feed[0]["summary"]


def test_other_players_events_are_excluded():
    events = [
        _ev("BUILD_FINISHED", {"building": "farm", "level_to": 1, "village_id": "v_999"}, 5, "x1"),
        _ev("COMMAND_REJECTED", {"command_type": "TRAIN", "reason": "x", "player_id": "someone_else"}, 6, "x2"),
    ]
    assert _feed(events) == []


def test_battle_report_merges_as_raid_result():
    reports = [
        {"kind": "battle", "attacker_id": "p1", "winner": "ATTACKER", "loot_total": 35, "resolve_tick": 22, "id": "b1"},
        {"kind": "battle", "attacker_id": "p1", "winner": "DEFENDER", "loot_total": 0, "resolve_tick": 30, "id": "b2"},
    ]
    feed = _feed([], reports)
    raids = [it for it in feed if it["kind"] == "RAID_RESULT"]
    assert len(raids) == 2
    win = next(it for it in raids if it["tick"] == 22)
    loss = next(it for it in raids if it["tick"] == 30)
    assert "victory" in win["summary"].lower() and "loot 35" in win["summary"]
    assert "defeat" in loss["summary"].lower() or "loss" in loss["summary"].lower()
    co = win.get("combat_outcome") or {}
    assert co.get("verdict") == "Victory" and co.get("headline")


def test_scout_result_includes_dungeon_rumor():
    events = [_ev("SCOUT_REPORT", {"to_x": 2, "to_y": 0, "terrain_type": "plains",
                                   "occupied_by": "npc_village_0", "player_id": "p1"}, 9, "e3")]
    feed = _feed(events)
    scout = next(it for it in feed if it["kind"] == "SCOUT_RESULT")
    assert "dungeon_rumor" in scout
    assert "ruin" in scout["dungeon_rumor"].lower() or "dungeon" in scout["dungeon_rumor"].lower()


def test_combat_outcome_includes_first_blood_when_on_report():
    reports = [{"kind": "battle", "attacker_id": "p1", "winner": "ATTACKER", "to": "npc_village_0",
                "loot_total": 10, "resolve_tick": 22, "id": "b1",
                "first_blood": {"schema": "first_blood_reward_v1", "resources": {"wood": 15, "iron": 12},
                                "hero_xp": 25, "unlock_hint": "Probuď velitele v Army."}}]
    feed = _feed([], reports)
    co = feed[0]["combat_outcome"]
    assert co.get("first_blood")
    assert "First blood" in co.get("body", "")
    assert co.get("next_step") == "Probuď velitele v Army."
