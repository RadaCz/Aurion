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


def _build_options(data: dict) -> list[dict]:
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    secs = panel.get("sections")
    assert isinstance(secs, list)
    b = [s for s in secs if isinstance(s, dict) and s.get("kind") == "build"]
    assert len(b) == 1
    opts = b[0].get("options")
    assert isinstance(opts, list)
    return [o for o in opts if isinstance(o, dict)]


def test_build_options_disabled_have_human_hint_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "0")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="r1")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d0 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
    vid = str(d0.get("village_id") or "")
    assert vid

    # Start any build to make the build section busy and disable options.
    write_command(
        str(wd),
        player_id="p1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": vid, "building": "warehouse"},
        client_request_id="tx_build_busy_1",
    )
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d1 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)
    opts = _build_options(d1)
    assert len(opts) > 0

    for o in opts:
        if bool(o.get("can_start")):
            continue
        # Fail-closed CTA.
        assert o.get("cta") is None
        hh = str(o.get("human_hint") or "").strip()
        assert hh, "disabled build option must have human_hint"
