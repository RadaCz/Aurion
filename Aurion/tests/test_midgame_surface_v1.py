"""midgame_surface_v1 tests."""

from game.mvp.midgame_surface_v1 import build_midgame_surface


def test_dungeon_rumor_after_scout():
    doc = build_midgame_surface(
        content_arc={"act": 1},
        player_feed=[{"kind": "SCOUT_RESULT", "summary": "Scouted"}],
        session_moment={"depth_tease": {"label": "🏚️ Ruiny", "hint": "Po win odemkneš dungeon."}},
        dungeon_suggestion={"x": 2, "y": 3},
    )
    assert doc["schema"] == "midgame_surface_v1"
    pinned = [c for c in doc["chips"] if c.get("pinned")]
    assert len(pinned) == 1
    assert pinned[0]["id"] == "dungeon_rumor"


def test_market_chip_act2():
    doc = build_midgame_surface(
        content_arc={"act": 2},
        player_feed=[],
        market_suggestion={"npc_give": {"clay": 30}, "npc_want": {"wood": 50}},
    )
    kinds = {c["id"] for c in doc["chips"]}
    assert "market_npc" in kinds


def test_salvage_craft_act3():
    doc = build_midgame_surface(
        content_arc={"act": 3},
        salvage_suggestion={"label": "Rozlož meč"},
        craft_suggestion={"label": "Vykovat"},
    )
    ids = {c["id"] for c in doc["chips"]}
    assert "salvage_tease" in ids
    assert "craft_tease" in ids
