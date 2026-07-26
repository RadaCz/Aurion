"""player_flow second loop: market + dungeon one-click actions."""

from game.mvp.player_flow_v1 import build_player_flow


def _base(**kw):
    st = {
        "tick": 50, "village_id": "v1",
        "village": {"id": "v1", "resources": {"wood": 200, "clay": 50, "iron": 50, "food": 100},
                    "buildings": {"farm": 1, "warehouse": 1, "barracks": 1}},
        "troops": {"militia": 8},
        "queues": {"build": [], "train": []},
        "economy_pressure": [],
        "player_feed": [],
        "quest_rail": kw.get("quest_rail") or {},
        "target_deck": [],
        "market_suggestion": kw.get("market_suggestion") or {
            "npc_give": {"clay": 30}, "npc_want": {"wood": 50},
            "player_create": {"give": {"wood": 40}, "get": {"clay": 24}},
        },
        "dungeon_suggestion": kw.get("dungeon_suggestion"),
    }
    st.update({k: v for k, v in kw.items() if k not in ("quest_rail", "market_suggestion", "dungeon_suggestion")})
    return st


def test_market_create_action_when_quest_active():
    pf = build_player_flow(_base(quest_rail={
        "active_id": "t2_create_market_offer", "label": "Create Market Offer",
        "description": "Create offer", "cta": {"action": "tab:season_meta"},
    }), player_id="p1")
    act = next((a for a in pf["available_actions"] if a["id"] == "market_create_suggested"), None)
    assert act is not None
    assert act["api"] == "/api/game/quick/market_create_suggested"


def test_market_accept_npc_when_quest_active():
    pf = build_player_flow(_base(quest_rail={
        "active_id": "t2_accept_market_offer", "label": "Accept Market Offer",
        "description": "Accept", "cta": {"action": "tab:season_meta"},
    }), player_id="p1")
    act = next((a for a in pf["available_actions"] if a["id"] == "market_accept_npc"), None)
    assert act is not None
    assert act["api"] == "/api/game/quick/market_accept_npc"


def test_dungeon_enter_when_quest_and_suggestion():
    pf = build_player_flow(_base(
        quest_rail={"active_id": "t2_spend_dungeon_key", "label": "Spend key",
                    "description": "Enter dungeon", "cta": {"action": "dungeon:raid:safe"}},
        dungeon_suggestion={"x": 4, "y": 5},
    ), player_id="p1")
    act = next((a for a in pf["available_actions"] if a["id"] == "dungeon_enter"), None)
    assert act is not None
    # B8: the guided dungeon-enter now carries recommended_militia (squad_cap - equipped gear bodies) so
    # the client sends a party that fits the command cap instead of the whole army (squad_too_large).
    assert act["payload"].get("x") == 4 and act["payload"].get("y") == 5
    assert isinstance(act["payload"].get("recommended_militia"), int)
