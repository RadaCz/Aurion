"""quick/* route extraction contract (v657): behavior preserved after moving out of service.py.

Asserts the wiring (service.py delegates; helper has no Studio import) AND the end-to-end HTTP
contract that must NOT change: valid payloads keep their status, invalid payloads keep their error.
"""

from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json_url

ROOT = Path(__file__).resolve().parents[1]


def _contract() -> str:
    return str(ROOT / "game" / "contracts" / "game_contract_v0.json")


def test_route_module_and_wiring():
    helper = (ROOT / "clients" / "game_api" / "quick_actions_route.py").read_text(encoding="utf-8")
    assert "def handle_quick_post(" in helper
    assert "import studio" not in helper and "from studio" not in helper  # invariant #5
    svc = (ROOT / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    assert "from clients.game_api.quick_actions_route import handle_quick_post" in svc


def _post(base, path, body):
    st, j, _h = http_json_url(base + path, "POST", body=body)
    return st, (j if isinstance(j, dict) else {})


def test_quick_endpoints_preserve_contract(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg")
    run(str(wd), contract_path=_contract(), ticks=2)

    with start_game_api_server(workdir=str(wd)) as (_srv, port):
        base = f"http://127.0.0.1:{port}"
        cr = {"player_id": "p1", "client_request_id": "c1"}

        # valid build -> 200
        st, _ = _post(base, "/api/game/quick/build?building=farm", cr)
        assert st == 200

        # valid train -> 200
        st, _ = _post(base, "/api/game/quick/train?unit=militia&n=3", {"player_id": "p1", "client_request_id": "c2"})
        assert st == 200

        # scout missing coords -> 400 bad_coords (fail-closed, never 500)
        st, e = _post(base, "/api/game/quick/scout", {"player_id": "p1", "client_request_id": "c3"})
        assert st == 400 and e.get("error") == "bad_coords"

        # missing player_id -> 400
        st, e = _post(base, "/api/game/quick/build?building=farm", {"client_request_id": "c4"})
        assert st == 400 and e.get("error") == "missing_player_id"

        # missing client_request_id -> 400
        st, e = _post(base, "/api/game/quick/build?building=farm", {"player_id": "p1"})
        assert st == 400 and e.get("error") == "missing_client_request_id"
