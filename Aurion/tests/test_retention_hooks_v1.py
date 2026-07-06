"""retention_hooks_v1: cliffhangers, daily surface, session summary."""

from __future__ import annotations

from game.mvp.retention_hooks_v1 import build_retention_surface


def _state(*, tick: int = 10) -> dict:
    return {
        "tick": tick,
        "queues": {
            "build": [{"building": "barracks", "level": 1, "ready_tick": tick + 5, "started_tick": tick}],
            "train": [],
        },
        "travels": [
            {
                "phase": "outbound",
                "execute_tick": tick + 3,
                "travel_type": "RAID_RESOLVE",
            }
        ],
        "quest_rail": {
            "label": "Win vs NPC",
            "progress": {"current": 0, "target": 1},
            "claimable": [],
        },
        "player_flow": {"near_future_unlocks": [{"label": "Dungeon rumor nearby"}]},
    }


def test_retention_surface_schema():
    st = _state()
    rs = build_retention_surface(
        "examples/game_workdir",
        player_id="p1",
        tick=st["tick"],
        queues=st["queues"],
        travels=st["travels"],
        quest_rail=st["quest_rail"],
        player_flow=st["player_flow"],
    )
    assert rs["schema"] == "retention_surface_v1"
    assert isinstance(rs["cliffhangers"], list)
    assert len(rs["cliffhangers"]) >= 2
    assert rs["primary_cliffhanger"] is not None
    assert "session_summary" in rs
    assert rs["session_summary"]["headline"]


def test_cliffhanger_ticks_remaining():
    st = _state(tick=100)
    rs = build_retention_surface(
        "examples/game_workdir",
        player_id="p1",
        tick=st["tick"],
        queues=st["queues"],
        travels=st["travels"],
        quest_rail={},
        player_flow={},
    )
    raid = next(c for c in rs["cliffhangers"] if c["kind"] == "raid_incoming")
    assert raid["ticks_remaining"] == 3
    build = next(c for c in rs["cliffhangers"] if c["kind"] == "build_finishing")
    assert build["ticks_remaining"] == 5


def test_daily_disabled_without_v2():
    rs = build_retention_surface(
        "examples/game_workdir",
        player_id="p1",
        tick=1,
        queues={},
        travels=[],
        quest_rail={},
        player_flow={},
    )
    assert rs["daily"].get("enabled") is False
