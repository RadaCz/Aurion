from __future__ import annotations

from pathlib import Path

from game.client_writer import write_command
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


def _recent_reports_items(data: dict) -> list[dict]:
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    secs = panel.get("sections")
    assert isinstance(secs, list)
    rr = [s for s in secs if isinstance(s, dict) and s.get("kind") == "recent_reports"]
    assert len(rr) == 1
    items = rr[0].get("items")
    assert isinstance(items, list)
    return [x for x in items if isinstance(x, dict)]


def test_recent_reports_marks_last_result_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="r1")
    run_tick(str(wd), contract_path=contract)

    # Trigger a report-producing action (build start).
    # Use deterministic client_request_id so idempotence path is stable.
    # Read village_id from status summary via tile_explain.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d0 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
    vid = str(d0.get("village_id") or "")
    assert vid
    write_command(
        str(wd),
        player_id="p1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": vid, "building": "warehouse"},
        client_request_id="tx_build_1",
    )
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d1 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
    items = _recent_reports_items(d1)
    # Section exists even if empty, but when items exist: first must be marked as last_result.
    if len(items) > 0:
        assert bool(items[0].get("is_last_result")) is True
        for it in items[1:]:
            assert bool(it.get("is_last_result")) is False
