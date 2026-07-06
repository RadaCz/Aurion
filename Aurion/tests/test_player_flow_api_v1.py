"""GET /api/game/player_flow endpoint (v645) + failure modes, over the real in-process server."""

from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json_url


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _get(base: str, path: str):
    st, body, _hdrs = http_json_url(base + path, "GET")
    return st, (body if isinstance(body, dict) else {})


def _setup(wd: Path):
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg")
    run(str(wd), contract_path=_contract(), ticks=2)


def test_player_flow_endpoint_and_failure_modes(tmp_path: Path):
    wd = tmp_path / "gw"
    _setup(wd)
    with start_game_api_server(workdir=str(wd)) as (_srv, port):
        base = f"http://127.0.0.1:{port}"

        st, pf = _get(base, "/api/game/player_flow?player_id=p1")
        assert st == 200, (st, pf)
        assert pf.get("schema") == "player_flow_v1"
        assert pf.get("current_goal") and isinstance(pf.get("available_actions"), list)

        # status also exposes it (same schema).
        st2, status = _get(base, "/api/game/status?player_id=p1")
        assert st2 == 200
        assert (status.get("player_flow") or {}).get("schema") == "player_flow_v1"

        # failure modes
        st3, e3 = _get(base, "/api/game/player_flow")
        assert st3 == 400 and e3.get("error") == "missing_player_id"

        st4, e4 = _get(base, "/api/game/player_flow?player_id=nope_999")
        assert st4 == 404 and e4.get("error") == "player_not_found"
