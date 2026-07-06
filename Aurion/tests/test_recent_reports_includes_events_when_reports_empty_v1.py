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


def test_recent_reports_includes_events_when_reports_empty_v1(tmp_path, monkeypatch) -> None:
    """Product contract: recent_reports can fall back to events.jsonl when reports/*.json is empty."""
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Ensure reports dir exists but is empty.
    reports_dir = wd / "reports"
    reports_dir.mkdir(exist_ok=True)
    for p in reports_dir.iterdir():
        if p.is_file() and p.suffix == ".json":
            p.unlink()

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="r1")
    run_tick(str(wd), contract_path=contract)

    # Some flows may emit a report on tick; ensure the directory is empty so the fallback is exercised.
    for p in reports_dir.iterdir():
        if p.is_file() and p.suffix == ".json":
            p.unlink()

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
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
    assert len(items) >= 1
    # At least one item must be event-backed.
    assert any(isinstance(it, dict) and it.get("source") == "event" for it in items)
