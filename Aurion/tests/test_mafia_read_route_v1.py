"""mafia route extraction contract (Phase G)."""

from pathlib import Path

from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

ROOT = Path(__file__).resolve().parents[1]


def test_mafia_read_route_wiring():
    svc = (ROOT / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    mod = (ROOT / "clients" / "game_api" / "mafia_read_route.py").read_text(encoding="utf-8")
    assert "from clients.game_api.mafia_read_route import handle_mafia_get" in svc
    assert "def handle_mafia_get(" in mod
    assert "import studio" not in mod


def test_mafia_read_route_http(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    with start_game_api_server(workdir=str(wd)) as (_srv, port):
        st, doc, _ = http_json("127.0.0.1", port, "GET", "/api/game/mafia?player_id=p_mafia_route")
        assert st == 200, doc
        assert doc.get("schema") == "mafia_ops_v0"
        assert doc.get("player_id") == "p_mafia_route"
        assert isinstance(doc.get("ops"), list)
