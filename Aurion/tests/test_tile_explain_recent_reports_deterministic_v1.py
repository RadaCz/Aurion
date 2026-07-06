from __future__ import annotations

from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _register_player(*, port: int, player_id: str, x: int, y: int, client_request_id: str) -> None:
    st, _, _hdrs = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/register",
        body={
            "player_id": player_id,
            "nickname": player_id,
            "village_name": f"V_{player_id}",
            "x": int(x),
            "y": int(y),
            "client_request_id": client_request_id,
        },
    )
    assert st == 202


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int) -> dict:
    st, data, _hdrs = http_json(
        "127.0.0.1",
        port,
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


def _get_recent_reports_section(data: dict) -> dict:
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    secs = panel.get("sections")
    assert isinstance(secs, list)
    rr = [s for s in secs if isinstance(s, dict) and s.get("kind") == "recent_reports"]
    assert len(rr) == 1
    return rr[0]


def test_tile_explain_recent_reports_deterministic_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    w1.mkdir(); w2.mkdir()
    init_workdir(str(w1), seed=1, season_length_ticks=30)
    init_workdir(str(w2), seed=1, season_length_ticks=30)

    # Same actions -> same projection.
    for wd in [w1, w2]:
        with start_game_api_server(workdir=str(wd)) as (_httpd, port):
            _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
        run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(w1)) as (_httpd, port):
        d1 = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    with start_game_api_server(workdir=str(w2)) as (_httpd, port):
        d2 = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)

    rr1 = _get_recent_reports_section(d1)
    rr2 = _get_recent_reports_section(d2)
    assert rr1 == rr2
