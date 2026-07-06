from __future__ import annotations

import json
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


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int):
    st, data, _hdrs = http_json(
        "127.0.0.1",
        port,
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


def test_next_action_includes_last_result_link_when_report_exists_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="tx_reg")
    run_tick(str(wd), contract_path=contract)

    # First call to obtain village id.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
    vid = str(data.get("village_id") or "")
    assert vid

    # Create a deterministic report file that is relevant to this village.
    reports_dir = wd / "reports"
    reports_dir.mkdir(exist_ok=True)
    report_name = "custom_report_for_last_result.json"
    (reports_dir / report_name).write_text(
        json.dumps(
            {
                "schema": "custom_report_v1",
                "tick": 999,
                "village_id": vid,
                "player_id": "p1",
                "human_hint": "Custom last result",
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data2 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
        hint = data2.get("village_state_hint")
        assert isinstance(hint, dict)
        panel = hint.get("village_panel")
        assert isinstance(panel, dict)
        assert panel.get("schema") == "village_panel_v2"
        sections = panel.get("sections")
        assert isinstance(sections, list)
        next_sec = [s for s in sections if isinstance(s, dict) and s.get("kind") == "next_action"][0]
        lr = next_sec.get("last_result")
        assert isinstance(lr, dict)
        assert lr.get("report_id") == report_name
        url = str(lr.get("url") or "")
        assert url.endswith("/" + report_name)
