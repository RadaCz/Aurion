"""Defense battle is watchable from the defender's side (threat slice 3).

An NPC retaliation resolves through the shared combat system (rout + per-unit)
and writes a battle_report_v1 + replay. The player must see it as a DEFENDER-POV
report AND be able to watch the fight — so the feed item has to carry a resolvable
replay reference (not fall back to "the latest battle", which could be your raid).
"""

from __future__ import annotations

from game.mvp.player_feed_v1 import build_player_feed


def _feed_with_report(r, pid="p1"):
    return build_player_feed(events=[], reports_recent=[r], player_id=pid,
                             owned_village_ids=["v_001"], limit=15)


def _defender_report(*, winner, eid, rid):
    return {
        "kind": "battle", "defender_id": "p1", "attacker_id": "npc_0",
        "winner": winner, "defender_losses": {"militia": 2}, "loot": {"wood": 5},
        "event_id": eid, "replay_id": rid, "resolve_tick": 20,
    }


def test_defender_victory_is_watchable():
    feed = _feed_with_report(_defender_report(winner="defender", eid="evt_ret_1", rid="battle_evt_ret_1"))
    ret = [it for it in feed if it.get("kind") == "RETALIATION_RESULT"]
    assert ret, "a defender battle must surface as a defender-POV RETALIATION_RESULT"
    it = ret[0]
    assert it["combat_outcome"]["verdict"] == "Victory"
    # the defense fight is watchable — a resolvable replay reference is present
    assert it.get("replay_id") == "battle_evt_ret_1" or it.get("event_id") == "evt_ret_1"


def test_defender_defeat_is_watchable():
    feed = _feed_with_report(_defender_report(winner="attacker", eid="evt_ret_2", rid="battle_evt_ret_2"))
    it = [x for x in feed if x.get("kind") == "RETALIATION_RESULT"][0]
    assert it["combat_outcome"]["verdict"] == "Defeat"
    assert it.get("replay_id") == "battle_evt_ret_2" or it.get("event_id") == "evt_ret_2"
