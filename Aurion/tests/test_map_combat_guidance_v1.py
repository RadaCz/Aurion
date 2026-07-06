"""Map guidance points at target deck during first combat loop."""

from game.mvp.map_guidance import apply_target_deck_map_guidance
from game.mvp.player_flow_v1 import build_player_flow


def test_apply_target_deck_overrides_expedition_guidance():
    mg = {
        "schema": "map_guidance_v1",
        "recommended_target": {
            "kind": "expedition",
            "tile": {"x": 1, "y": 0},
            "reason_codes": ["GUIDE_NEAREST_UNEXPLORED"],
        },
    }
    deck = [{
        "id": "npc_camp_5_0",
        "kind": "npc_camp",
        "action_kind": "scout",
        "tile": {"x": 5, "y": 0},
        "headline": "Slabý NPC camp · scoutni nejdřív",
    }]
    out = apply_target_deck_map_guidance(mg, target_deck=deck, first_combat_done=False)
    rt = out["recommended_target"]
    assert rt["tile"] == {"x": 5, "y": 0}
    assert rt["action_kind"] == "scout"
    assert "GUIDE_FIRST_COMBAT_TARGET" in rt["reason_codes"]


def test_apply_target_deck_skipped_after_first_combat():
    mg = {"schema": "map_guidance_v1", "recommended_target": {"kind": "expedition", "tile": {"x": 1, "y": 0}}}
    deck = [{"action_kind": "raid", "tile": {"x": 5, "y": 0}}]
    out = apply_target_deck_map_guidance(mg, target_deck=deck, first_combat_done=True)
    assert out["recommended_target"]["tile"] == {"x": 1, "y": 0}


def test_train_quest_yields_scout_when_army_ready():
    deck = [{
        "action_kind": "scout",
        "tile": {"x": 5, "y": 0},
        "action": {"api": "/api/game/quick/scout", "payload": {"x": 5, "y": 0}},
    }]
    st = {
        "tick": 20,
        "village_id": "v_001",
        "village": {
            "id": "v_001",
            "resources": {"wood": 200, "clay": 200, "iron": 200, "food": 200},
            "buildings": {"farm": 1, "crop_field": 1, "barracks": 1, "warehouse": 1},
        },
        "troops": {"militia": 6},
        "queues": {"build": [], "train": []},
        "economy_pressure": [],
        "player_feed": [],
        "target_deck": deck,
        "quest_rail": {
            "active_id": "t2_train_militia",
            "label": "Natrénuj militii",
            "first_combat_done": False,
        },
    }
    pf = build_player_flow(st, player_id="p1")
    assert any(a.get("id") == "target_scout" for a in pf["available_actions"])
    assert not any(str(a.get("id", "")).startswith("train_") for a in pf["available_actions"])
    assert pf["phase"] in ("first_scout", "ready_to_raid")
    assert pf["available_actions"][0].get("id") == "target_scout"
