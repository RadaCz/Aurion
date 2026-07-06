"""Extracted route modules import cleanly."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_village_route_module():
    src = (ROOT / "clients" / "game_api" / "village_route.py").read_text(encoding="utf-8")
    assert "/api/game/village" in src
    assert "village_view_v1" in src


def test_dao_route_module():
    src = (ROOT / "clients" / "game_api" / "dao_route.py").read_text(encoding="utf-8")
    assert "/api/dao/proposals" in src


def test_reports_route_module():
    src = (ROOT / "clients" / "game_api" / "reports_route.py").read_text(encoding="utf-8")
    assert "/api/game/reports" in src
    assert "handle_reports_get" in src


def test_ops_route_module():
    src = (ROOT / "clients" / "game_api" / "ops_route.py").read_text(encoding="utf-8")
    assert "/api/game/ops/status" in src
    assert "/api/game/activity" in src
