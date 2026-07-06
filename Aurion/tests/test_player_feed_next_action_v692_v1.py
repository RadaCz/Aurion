"""v694 — scout feed items include actionable next_action."""

from __future__ import annotations

from game.mvp.player_feed_v1 import build_player_feed


def test_scout_result_next_action_raid():
    events = [{
        "id": "e1",
        "execute_tick": 5,
        "type": "SCOUT_REPORT",
        "payload": {
            "player_id": "p1",
            "to_x": 1,
            "to_y": 0,
            "terrain_type": "forest",
            "occupied_by": "npc_1",
        },
    }]
    feed = build_player_feed(events=events, reports_recent=[], player_id="p1", owned_village_ids=set(), player_militia=5)
    scout = next(it for it in feed if it.get("kind") == "SCOUT_RESULT")
    assert scout.get("next_action")
    assert scout["next_action"].get("api") == "/api/game/quick/raid"
