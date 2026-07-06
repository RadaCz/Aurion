"""mafia_surface_v1 tests."""

from game.mvp.mafia_surface_v1 import build_mafia_surface


def test_mafia_surface_empty_without_ops():
    doc = build_mafia_surface(world={"tick": 10}, player_id="p1", tick=10)
    assert doc["schema"] == "mafia_surface_v1"
    assert doc["active_ops"] == []
    assert len(doc["branch_choices"]) == 3
    assert doc["visible"] is True


def test_mafia_surface_branch_choices_locked_without_hq():
    doc = build_mafia_surface(world={"tick": 10}, player_id="p1", tick=10, village_buildings={})
    assert doc["has_hq"] is False
    assert all(not c.get("available") for c in doc["branch_choices"])


def test_mafia_surface_pending_op_for_player():
    world = {
        "tick": 5,
        "mafia_ops": [
            {
                "op_id": "op1",
                "type": "EXTORT",
                "player_id": "p1",
                "target_village_id": "v2",
                "resolve_tick": 8,
                "status": "PENDING",
            },
            {
                "op_id": "op2",
                "type": "SABOTAGE",
                "player_id": "p2",
                "resolve_tick": 9,
                "status": "PENDING",
            },
        ],
    }
    doc = build_mafia_surface(
        world=world,
        player_id="p1",
        tick=5,
        village_buildings={"mafia_hq": 1},
    )
    assert doc["has_hq"] is True
    assert doc["visible"] is True
    assert len(doc["active_ops"]) == 1
    assert doc["active_ops"][0]["type"] == "EXTORT"
    assert doc["active_ops"][0]["ticks_left"] == 3
