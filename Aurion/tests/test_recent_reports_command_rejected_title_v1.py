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


def test_recent_reports_event_command_rejected_title_and_hint_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="tx_reg")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
    vid = str(data.get("village_id") or "")
    assert vid

    # Ensure reports/ exists but has no JSON reports (forces event fallback).
    reports_dir = wd / "reports"
    reports_dir.mkdir(exist_ok=True)
    for p in reports_dir.glob("*.json"):
        p.unlink()

    # Append a COMMAND_REJECTED event.
    ev = {
        "schema": "event_v0",
        "id": "e_rej_1",
        "type": "COMMAND_REJECTED",
        "execute_tick": 123,
        "payload": {
            "player_id": "p1",
            "village_id": vid,
            "reason": "insufficient_resources",
            "detail": "Need more wood.",
        },
    }
    with (wd / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, sort_keys=True) + "\n")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data2 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
        hint = data2.get("village_state_hint")
        assert isinstance(hint, dict)
        panel = hint.get("village_panel")
        assert isinstance(panel, dict)
        sections = panel.get("sections")
        assert isinstance(sections, list)
        rr = [s for s in sections if isinstance(s, dict) and s.get("kind") == "recent_reports"][0]
        items = rr.get("items")
        assert isinstance(items, list) and items
        it0 = items[0]
        assert isinstance(it0, dict)
        assert str(it0.get("title") or "").startswith("Rejected"), "COMMAND_REJECTED should render as Rejected: <reason>"
        assert str(it0.get("human_hint") or "").strip(), "COMMAND_REJECTED should have non-empty human_hint"
