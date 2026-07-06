"""v695 — player feed next_action on key report kinds."""

from __future__ import annotations

from game.mvp.player_feed_v1 import build_player_feed


def test_build_finished_next_action():
    events = [{
        "type": "BUILD_FINISHED",
        "execute_tick": 10,
        "id": "e1",
        "payload": {"building": "farm", "level_to": 1, "village_id": "v1", "player_id": "p1"},
    }]
    feed = build_player_feed(
        events=events,
        reports_recent=[],
        player_id="p1",
        owned_village_ids=["v1"],
    )
    assert feed[0]["kind"] == "BUILD_FINISHED"
    na = feed[0].get("next_action", {})
    assert na.get("label_key") == "report.action.open_fields"
    assert na.get("tab") == "village"


def test_train_finished_next_action():
    events = [{
        "type": "TRAIN_COMPLETE",
        "execute_tick": 11,
        "id": "e2",
        "payload": {"amount": 2, "unit": "militia", "village_id": "v1", "player_id": "p1"},
    }]
    feed = build_player_feed(
        events=events,
        reports_recent=[],
        player_id="p1",
        owned_village_ids=["v1"],
        player_militia=2,
    )
    assert feed[0]["kind"] == "TRAIN_FINISHED"
    assert feed[0].get("next_action", {}).get("label_key")


def test_raid_result_next_action():
    feed = build_player_feed(
        events=[],
        reports_recent=[{
            "kind": "battle",
            "attacker_id": "p1",
            "winner": "p1",
            "resolve_tick": 12,
            "loot_total": 5,
        }],
        player_id="p1",
        owned_village_ids=["v1"],
    )
    assert feed[0]["kind"] == "RAID_RESULT"
    assert feed[0].get("next_action", {}).get("label_key")
