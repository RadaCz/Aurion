from pathlib import Path

import pytest

from clients.game_api.ui_home_route import build_ui_home
from clients.game_api.ui_world_route import build_ui_world

pytestmark = [pytest.mark.contract]


def test_ui_home_movements_from_travels():
    home = build_ui_home({
        "travels": [{"schema": "travel_v1", "phase": "outbound", "to_x": 3, "to_y": 4, "execute_tick": 10}],
        "village": {"resources": {}, "buildings": {}},
    })
    assert len(home["movements"]) == 1
    assert home["movements"][0]["phase"] == "outbound"


def test_ui_world_schema_keys():
    world = build_ui_world({"tick": 5, "travels": [], "target_deck": []})
    assert world["schema"] == "ui_world_v1"
    for key in ("tick", "travels", "sieges", "targets", "recommended_target", "threats"):
        assert key in world


def test_ui_world_travels_and_sieges():
    world = build_ui_world({
        "tick": 3,
        "travels": [{"schema": "travel_v1", "from_x": 0, "to_x": 1, "execute_tick": 8}],
        "sieges_view": [{"schema": "siege_view_v1", "target_x": 2, "target_y": 2, "progress_ticks": 1, "required_ticks": 4}],
        "target_deck": [{"headline": "NPC camp", "tile": {"x": 1, "y": 1}}],
    })
    assert len(world["travels"]) == 1
    assert len(world["sieges"]) == 1
    assert world["targets"][0]["headline"] == "NPC camp"


def test_ui_world_preserves_target_action_contract():
    action = {"api": "/api/game/quick/scout", "payload": {"x": 1, "y": 1}}
    world = build_ui_world({
        "target_deck": [{
            "headline": "NPC camp",
            "tile": {"x": 1, "y": 1},
            "action": action,
            "stakes": {"reward_text": "loot"},
            "recommended_troops": {"militia": 2},
        }],
    })
    assert world["targets"][0]["action"] == action
    assert world["targets"][0]["recommended_troops"] == {"militia": 2}


def test_ui_world_reads_canonical_sieges_key():
    world = build_ui_world({"sieges": [{"target_x": 2, "target_y": 3}]})
    assert world["sieges"] == [{"target_x": 2, "target_y": 3}]


def test_ui_world_route_module_exists():
    src = (Path(__file__).resolve().parents[1] / "clients" / "game_api" / "ui_world_route.py").read_text(encoding="utf-8")
    assert "def handle_ui_world" in src
    assert "def build_ui_world" in src


def test_service_wires_ui_world():
    svc = (Path(__file__).resolve().parents[1] / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    assert 'path == "/api/game/ui/world"' in svc
