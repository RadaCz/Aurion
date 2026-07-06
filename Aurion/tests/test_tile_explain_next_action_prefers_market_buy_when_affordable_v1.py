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


def test_tile_explain_next_action_prefers_market_buy_when_affordable_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="reg_1")
    run_tick(str(wd), contract_path=contract)

    # Provide GOLD for the buyer via the deterministic wallet ledger.
    (wd / "wallet_ledger.jsonl").write_text(
        json.dumps({"schema": "wallet_event_v1", "tx_id": "mint_p1_1", "from": "mint", "to": "p1", "amount": {"GOLD": 100}}, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )

    # Seed a minimal hero market offer (cheapest).
    hero_market_doc = {
        "schema": "hero_market_v1",
        "schema_version": 1,
        "seq": 1,
        "offers": [
            {
                "offer_id": "offer_0001",
                "seller_id": "seller",
                "price": {"currency": "GOLD", "amount": 10},
                "list_tx_id": "tx_list_1",
            }
        ],
    }
    (wd / "hero_market.json").write_text(json.dumps(hero_market_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    na = data.get("next_action")
    assert isinstance(na, dict)
    assert na.get("schema") == "tile_next_action_v1"
    assert bool(na.get("can_start")) is True
    cta = na.get("cta")
    assert isinstance(cta, dict)
    assert cta.get("command_type") == "HERO_MARKET_BUY"
    pb64 = cta.get("payload_b64")
    assert isinstance(pb64, str) and pb64
