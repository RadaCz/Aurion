"""v694 — player_flow actions expose effect and next_hint_key."""

from __future__ import annotations

from game.mvp.player_flow_actions_v1 import (
    build_action_effect,
    enrich_action_economy,
)


def test_build_farm_effect_and_hint_key():
    action = {"id": "build_farm", "api": "/api/game/quick/build", "query": {"building": "farm"}}
    v = {
        "buildings": {"farm": 0, "crop_field": 0},
        "tile_resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10},
    }
    eff = build_action_effect(action, village=v, buildings=v["buildings"], ruleset_params={"resource_rate_per_tick": 5})
    assert eff.get("production_delta", {}).get("food", 0) >= 1


def test_build_warehouse_effect():
    action = {"id": "build_warehouse", "api": "/api/game/quick/build"}
    eff = build_action_effect(action, buildings={"warehouse": 1})
    assert int(eff.get("capacity_delta", {}).get("storage", 0)) > 0


def test_enrich_includes_effect_and_next_hint_key():
    action = {
        "id": "build_farm",
        "api": "/api/game/quick/build",
        "enabled": True,
    }
    out = enrich_action_economy(
        action,
        buildings={"farm": 0, "crop_field": 0},
        resources={"wood": 999, "clay": 999, "iron": 999, "food": 999},
        village={
            "buildings": {"farm": 0, "crop_field": 0},
            "tile_resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10},
        },
        ruleset_params={"resource_rate_per_tick": 5},
    )
    assert out.get("effect")
    assert out.get("next_hint_key")
    assert "next_hint" not in out
