"""v696 — target deck exposes strategy grid metadata."""

from __future__ import annotations

from game.mvp.target_deck_v1 import build_target_deck


def test_target_deck_travel_and_loot_fields():
    deck = build_target_deck(
        candidates=[{"x": 2, "y": 0, "kind": "npc_camp", "owner_id": "npc_a", "terrain_type": "plains"}],
        player_militia=4,
        scouted_xy={"2,0"},
        home_xy=(0, 0),
        limit=3,
    )
    assert deck
    card = deck[0]
    assert card.get("travel_ticks", 0) >= 1
    assert "risk_band" in card
    assert "loot_estimate" in card
    assert card.get("recommended_action")


def test_world_js_map_tile_footer():
    from pathlib import Path

    world = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "world.js").read_text(encoding="utf-8")
    assert "map-tile-footer" in world
    assert "travel_ticks" in world
