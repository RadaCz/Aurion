"""market route extraction contract (Phase G)."""

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json_url

ROOT = Path(__file__).resolve().parents[1]


def test_market_read_route_wiring():
    svc = (ROOT / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    read_mod = (ROOT / "clients" / "game_api" / "market_read_route.py").read_text(encoding="utf-8")
    api_mod = (ROOT / "clients" / "game_api" / "market_api_route.py").read_text(encoding="utf-8")
    assert "from clients.game_api.market_read_route import handle_market_get" in svc
    assert "from clients.game_api.market_api_route import handle_market_get_api" in svc
    assert "def handle_market_get(" in read_mod
    assert "def handle_market_get_api(" in api_mod
    assert "import studio" not in read_mod
    assert "import studio" not in api_mod


def test_market_offers_and_locks_http(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    write_command(str(wd), "p1", "FOUND_VILLAGE", {"name": "P1"}, client_request_id="fv")
    run(str(wd), contract_path=str(ROOT / "game" / "contracts" / "game_contract_v0.json"), ticks=1)

    with start_game_api_server(workdir=str(wd)) as (_srv, port):
        base = f"http://127.0.0.1:{port}"
        st, doc, _ = http_json_url(base + "/api/game/market/offers?limit=10", "GET")
        assert st == 200 and doc.get("schema") == "market_v0" and isinstance(doc.get("items"), list)
        st2, doc2, _ = http_json_url(base + "/api/game/market/locks", "GET")
        assert st2 == 200 and doc2.get("schema") == "market_locks_v1"


def test_market_list_offers_http(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    write_command(str(wd), "p1", "FOUND_VILLAGE", {"name": "P1"}, client_request_id="fv")
    run(str(wd), contract_path=str(ROOT / "game" / "contracts" / "game_contract_v0.json"), ticks=1)

    with start_game_api_server(workdir=str(wd)) as (_srv, port):
        base = f"http://127.0.0.1:{port}"
        st, doc, _ = http_json_url(base + "/api/game/market/list_offers?player_id=p1&status=OPEN&limit=10", "GET")
        assert st == 200 and doc.get("ok") is True and isinstance(doc.get("offers"), list)


def test_market_offers_get_is_readonly(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    write_command(str(wd), "p1", "FOUND_VILLAGE", {"name": "P1"}, client_request_id="fv")
    run(str(wd), contract_path=str(ROOT / "game" / "contracts" / "game_contract_v0.json"), ticks=1)
    mpath = wd / "market.json"
    mpath.write_text(
        json.dumps({"schema": "market_v0", "schema_version": 1, "seq": 1, "offers": {}}) + "\n",
        encoding="utf-8",
    )
    before = mpath.read_text(encoding="utf-8")
    mtime_before = mpath.stat().st_mtime

    with start_game_api_server(workdir=str(wd)) as (_srv, port):
        base = f"http://127.0.0.1:{port}"
        st, doc, _ = http_json_url(base + "/api/game/market/offers?limit=10", "GET")
        assert st == 200 and doc.get("schema") == "market_v0"
        after = mpath.read_text(encoding="utf-8")
        assert after == before
        assert mpath.stat().st_mtime == mtime_before
