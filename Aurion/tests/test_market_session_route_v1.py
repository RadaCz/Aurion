"""market_session_route extraction contract (Phase G)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_market_session_route_wiring():
    svc = (ROOT / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    mod = (ROOT / "clients" / "game_api" / "market_session_route.py").read_text(encoding="utf-8")
    assert "from clients.game_api.market_session_route import handle_market_session_post" in svc
    assert "def handle_market_session_post(" in mod
    assert "import studio" not in mod
    assert "/api/game/market/create" in mod
    assert "/api/game/market/accept" in mod
