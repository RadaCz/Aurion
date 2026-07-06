"""social_surface_v1 + content_arc_v1 tests."""

from __future__ import annotations

from game.mvp.content_arc_v1 import build_content_arc
from game.mvp.social_surface_v1 import build_social_surface


def test_social_surface_schema():
    soc = build_social_surface("examples/game_workdir", player_id="p1", village_id="village_360a3e7a95c6")
    assert soc["schema"] == "social_surface_v1"
    assert soc["rank"] >= 1
    assert "headline" in soc


def test_content_arc_act1_from_session_phase():
    arc = build_content_arc(session_phase="first_scout", quest_rail={}, player_feed=[])
    assert arc["schema"] == "content_arc_v1"
    assert arc["act"] == 1
    assert "First strike" in arc["title"]


def test_content_arc_act3_after_many_raids():
    feed = [{"kind": "RAID_RESULT", "combat_outcome": {"verdict": "Victory"}}] * 5
    arc = build_content_arc(session_phase="expansion", quest_rail={"first_combat_done": True}, player_feed=feed)
    assert arc["act"] == 3
