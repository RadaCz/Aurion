from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.wallet import append_wallet_event_deduped
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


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


def test_recent_reports_includes_market_events_v1(tmp_path, monkeypatch) -> None:
    """Product contract: recent_reports event fallback includes HERO_MARKET_* events relevant to the player."""
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    # Ensure reports dir exists but is empty so the events.jsonl fallback is used.
    reports_dir = wd / "reports"
    reports_dir.mkdir(exist_ok=True)
    for p in reports_dir.iterdir():
        if p.is_file() and p.suffix == ".json":
            p.unlink()

    # Create villages + heroes, list and buy one gear item (real market flow).
    from game.client_writer import write_command

    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    write_command(str(wd), "p_sell", "FOUND_VILLAGE", {"x": 1, "y": 0, "village_name": "Seller"}, client_request_id="sv")
    write_command(str(wd), "p_sell", "HERO_CREATE", {"class": "warrior"}, client_request_id="hs")
    write_command(str(wd), "p_buy", "FOUND_VILLAGE", {"x": 0, "y": 0, "village_name": "Buyer"}, client_request_id="bv")
    write_command(str(wd), "p_buy", "HERO_CREATE", {"class": "warrior"}, client_request_id="hb")
    run_tick(str(wd), contract_path=str(contract_path))

    # Seed seller inventory.json with a HERO_GEAR item (helmet_common exists in gear_templates).
    inv_path = wd / "inventory.json"
    if not inv_path.exists():
        inv_seed = {"schema": "inventory_v1", "items": [], "equipped": {}}
        inv_path.write_text(json.dumps(inv_seed, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    inv.setdefault("items", [])
    inv["items"].append({
        "item_id": "eq_hero_1",
        "type": "equipment",
        "key": "helmet_common",
        "slot": "helmet",
        "rarity": "common",
        "owner_id": "p_sell",
        "qty": 1,
    })
    inv_path.write_text(json.dumps(inv, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Buyer has enough GOLD.
    ok = append_wallet_event_deduped(
        str(wd),
        event={
            "schema": "wallet_ledger_event_v1",
            "tx_id": "mint_buy_1",
            "from": "mint",
            "to": "p_buy",
            "amount": {"GOLD": 100},
            "reason": "test_mint",
        },
    )
    assert ok is True

    # List + buy.
    write_command(str(wd), "p_sell", "HERO_MARKET_LIST", {"item_id": "eq_hero_1", "price_gold": 10}, client_request_id="list_1")
    run_tick(str(wd), contract_path=str(contract_path))
    market = json.loads((wd / "hero_market.json").read_text(encoding="utf-8"))
    offers = market.get("offers") or []
    assert isinstance(offers, list) and len(offers) == 1
    offer_id = str(offers[0].get("offer_id") or "")
    assert offer_id

    write_command(str(wd), "p_buy", "HERO_MARKET_BUY", {"offer_id": offer_id}, client_request_id="buy_1")
    run_tick(str(wd), contract_path=str(contract_path))

    # Keep reports empty so fallback is used.
    for p in reports_dir.iterdir():
        if p.is_file() and p.suffix == ".json":
            p.unlink()

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p_buy", x=0, y=0)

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
    assert any(isinstance(it, dict) and str(it.get("title") or "") == "Market: Bought" for it in items)
    it0 = items[0] if items else None
    assert isinstance(it0, dict)
    assert bool(it0.get("is_last_result")) is True
