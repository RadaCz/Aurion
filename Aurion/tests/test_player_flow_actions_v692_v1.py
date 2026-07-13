"""v693 — player_flow actions expose cost/duration/disabled_reason."""

from __future__ import annotations

from game.mvp.player_flow_actions_v1 import (
    build_action_cost,
    build_action_duration,
    enrich_action_economy,
)


def test_build_action_cost_farm():
    action = {"id": "build_farm", "api": "/api/game/quick/build", "query": {"building": "farm"}}
    cost = build_action_cost(action, buildings={"farm": 0})
    assert cost.get("wood", 0) > 0
    assert "clay" in cost


def test_train_action_cost_scales():
    # 2026-07-13 Round 3 friction rebase: archer 2/1/1/1 → 4/2/3/1 per unit.
    # For n=3: 12 wood, 6 clay, 9 iron, 3 food. See DECISIONS.md
    # 'Unit-cost friction rebase' and test_unit_cost_friction_v1.
    action = {
        "id": "train_archer_3",
        "api": "/api/game/quick/train",
        "query": {"unit": "archer", "n": 3},
    }
    cost = build_action_cost(action, buildings={"barracks": 1})
    assert cost.get("wood", 0) == 12
    assert cost.get("clay", 0) == 6
    assert cost.get("iron", 0) == 9
    assert cost.get("food", 0) == 3


def test_militia_train_has_cost():
    # 2026-07-13 Round 3 friction rebase: militia 0/0/0/0 → 2/2/1/1 per unit.
    # Test name updated from *_free to *_has_cost; the "free militia" era is
    # over. See DECISIONS.md 'Unit-cost friction rebase'.
    action = {
        "id": "train_militia_3",
        "api": "/api/game/quick/train",
        "query": {"unit": "militia", "n": 3},
    }
    cost = build_action_cost(action, buildings={"barracks": 1})
    # For n=3: 6 wood, 6 clay, 3 iron, 3 food.
    assert cost == {"wood": 6, "clay": 6, "iron": 3, "food": 3}


def test_enrich_action_economy_disabled_when_poor():
    action = {
        "id": "build_farm",
        "api": "/api/game/quick/build",
        "query": {"building": "farm"},
        "enabled": True,
    }
    out = enrich_action_economy(action, buildings={"farm": 0}, resources={"wood": 0, "clay": 0, "iron": 0, "food": 0})
    assert out.get("cost")
    assert out.get("duration_ticks", 0) >= 1
    assert out.get("disabled_reason")
    assert out.get("enabled") is False


def test_barracks_gate_strips_train_from_flow():
    from game.mvp.player_flow_v1 import build_player_flow

    pf = build_player_flow(
        {
            "tick": 10,
            "village_id": "v_001",
            "village": {
                "id": "v_001",
                "resources": {"wood": 200, "clay": 200, "iron": 200, "food": 200},
                "buildings": {"farm": 1, "lumberyard": 1},
            },
            "troops": {"militia": 1},
            "queues": {"build": [], "train": []},
            "economy_pressure": [],
            "player_feed": [],
            "target_deck": [],
        },
        player_id="p1",
    )
    ids = [str(a.get("id") or "") for a in pf.get("available_actions") or []]
    assert not any(i.startswith("train_") for i in ids)
