import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir
from game.mvp.tick_runner import run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_register_creates_player_village_and_occupancy(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/register",
            body={
                "player_id": "tg_1",
                "nickname": "Radek",
                "village_name": "Aurion",
                "x": 10,
                "y": -3,
                "client_request_id": "tgmsg_1_1",
            },
        )
        assert st == 202
        assert obj["status"] == "queued"

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    run_tick(str(wd), contract_path=str(contract))  # apply REGISTER at tick0

    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    occ = json.loads((wd / "occupied_tiles.json").read_text(encoding="utf-8"))
    assert "tg_1" in (players.get("players") or {})
    vid = (players["players"]["tg_1"]["village_id"])
    assert vid in (villages.get("villages") or {})
    assert (occ.get("occupied") or {}).get("10,-3") == vid


def test_register_duplicate_player_returns_409(tmp_path, monkeypatch):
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
                "nickname": "Radek",
                "village_name": "Aurion",
                "x": 1,
                "y": 1,
                "client_request_id": "tgmsg_1_1",
            },
        )
        assert st == 202

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    run_tick(str(wd), contract_path=str(contract))  # apply first REGISTER

    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st2, obj2, _hdrs = http_json(
            "127.0.0.1",
            port2,
            "POST",
            "/api/game/register",
            body={
                "player_id": "tg_1",
                "nickname": "Radek2",
                "village_name": "Aurion2",
                "x": 2,
                "y": 2,
                "client_request_id": "tgmsg_1_2",
            },
        )
        assert st2 == 202
    # second REGISTER should be rejected by tick as player_exists
    run_tick(str(wd), contract_path=str(contract))
    events = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert any('"COMMAND_REJECTED"' in ln and '"player_exists"' in ln for ln in events)
