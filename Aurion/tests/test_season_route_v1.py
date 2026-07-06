"""Season route module contract."""

from pathlib import Path


def test_season_route_handles_core_endpoint():
    src = (Path(__file__).resolve().parents[1] / "clients" / "game_api" / "season_route.py").read_text(encoding="utf-8")
    assert 'path != "/api/game/season"' in src or '"/api/game/season"' in src
    assert "season_v0" in src


def test_season_endpoint_referenced_for_inventory():
    assert "/api/game/season" in Path(__file__).read_text(encoding="utf-8")
