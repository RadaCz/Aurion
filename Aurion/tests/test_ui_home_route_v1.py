from pathlib import Path

import pytest

from clients.game_api.ui_home_route import build_ui_home

pytestmark = [pytest.mark.contract]


def test_ui_home_schema_keys():
    home = build_ui_home({"tick": 1, "village": {"resources": {}, "buildings": {}}})
    assert home["schema"] == "ui_home_v1"
    for key in ("hud", "village_scene", "queues", "movements", "attention", "last_outcome"):
        assert key in home


def test_ui_home_has_village_truth():
    home = build_ui_home({"has_village": False, "village": {"exists": False, "missing_reason": "no_village", "resources": {}, "buildings": {}}})
    assert home["hud"]["has_village"] is False
    assert home["village_scene"]["exists"] is False


def test_ui_home_attention_now_from_player_flow():
    home = build_ui_home({
        "player_flow": {
            "current_goal": {"label": "Build Farm"},
            "available_actions": [{"id": "build_farm", "label": "Postav Farmu", "enabled": True}],
        },
        "village": {"resources": {}, "buildings": {}},
    })
    assert home["attention"]["now"]["label"] == "Postav Farmu"
    assert home["attention"]["now"]["goal"]["label"] == "Build Farm"


def test_ui_home_route_module_exists():
    src = (Path(__file__).resolve().parents[1] / "clients" / "game_api" / "ui_home_route.py").read_text(encoding="utf-8")
    assert "def handle_ui_home" in src
    assert "def build_ui_home" in src


def test_service_wires_ui_home():
    svc = (Path(__file__).resolve().parents[1] / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    assert 'path == "/api/game/ui/home"' in svc
