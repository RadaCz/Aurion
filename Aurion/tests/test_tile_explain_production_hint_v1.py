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


def test_tile_explain_owned_village_includes_production_hint_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Register (command enqueue)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    # Apply register via one tick
    run_tick(str(wd), contract_path=contract)

    # Now tile_explain should see the village + production hint (owned + at_tile)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(data, dict)
        hint = data.get("village_state_hint")
        assert isinstance(hint, dict)
        prod = hint.get("production")
        assert isinstance(prod, dict)
        assert prod.get("schema") == "production_hint_v2"
        assert isinstance(prod.get("per_tick"), dict)
        assert isinstance(prod.get("caps"), dict)
        assert isinstance(prod.get("current"), dict)
        bd = prod.get("breakdown")
        assert isinstance(bd, dict)
        assert isinstance(bd.get("base_per_tick"), dict)
        assert isinstance(bd.get("mods"), list)


def test_tile_explain_off_tile_does_not_leak_production_hint_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=1&y=0",
        )
        assert st == 200
        assert isinstance(data, dict)
        hint = data.get("village_state_hint")
        if isinstance(hint, dict):
            assert "production" not in hint
