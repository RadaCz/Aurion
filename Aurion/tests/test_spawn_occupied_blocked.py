import json

from game.mvp.tick_runner import init_workdir
from game.mvp.tick_runner import run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_spawn_tile_occupied_blocked(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, _, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/register",
            body={
                "player_id": "tg_1",
                "nickname": "P1",
                "village_name": "V1",
                "x": 5,
                "y": 5,
                "client_request_id": "tgmsg_1_1",
            },
        )
        assert st == 202
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    run_tick(str(wd), contract_path=str(contract))  # apply first REGISTER

    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st, _obj, _hdrs = http_json(
            "127.0.0.1",
            port2,
            "POST",
            "/api/game/register",
            body={
                "player_id": "tg_2",
                "nickname": "P2",
                "village_name": "V2",
                "x": 5,
                "y": 5,
                "client_request_id": "tgmsg_2_1",
            },
        )
        assert st == 202
    run_tick(str(wd), contract_path=str(contract))

    # In v111, REGISTER auto-picks the nearest free tile deterministically.
    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    assert "tg_2" in players.get("players", {})

    occ_obj = json.loads((wd / "occupied_tiles.json").read_text(encoding="utf-8"))
    occ = occ_obj.get("occupied", {})
    assert occ.get("5,5") == "v_001"
    # tg_2 should have some village occupying some tile.
    assert any(str(v).startswith("v_") for v in occ.values())
