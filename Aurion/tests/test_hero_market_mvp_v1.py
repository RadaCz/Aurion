import json


from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.wallet import append_wallet_event_deduped, compute_wallet_balances


def _load_json(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_hero_market_list_and_buy_idempotent_by_tx_id(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Create heroes for seller and buyer.
    write_command(str(wd), "p_sell", "FOUND_VILLAGE", {}, client_request_id="sv")
    write_command(str(wd), "p_sell", "HERO_CREATE", {"class": "warrior"}, client_request_id="hs")
    write_command(str(wd), "p_buy", "FOUND_VILLAGE", {}, client_request_id="bv")
    write_command(str(wd), "p_buy", "HERO_CREATE", {"class": "warrior"}, client_request_id="hb")
    run_tick(str(wd), contract_path=str(contract))

    # Configure market fee via world_config (basis points) to hard-gate wiring.
    wc_path = wd / "world_config.json"
    wc = _load_json(wc_path) if wc_path.exists() else {"schema": "world_config_v1"}
    wc.setdefault("hero_market", {})
    wc["hero_market"]["fee_bp"] = 1000  # 10%
    wc["hero_market"]["fee_min"] = 0
    wc["hero_market"]["fee_sink_account"] = "treasury"
    wc_path.write_text(json.dumps(wc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if not (wd / "inventory.json").exists():
        inv_seed = {"schema": "inventory_v1", "items": [], "equipped": {}}
        (wd / "inventory.json").write_text(json.dumps(inv_seed, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Seed seller inventory.json with a HERO_GEAR item (helmet_common exists in gear_templates).
    inv = _load_json(wd / "inventory.json")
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
    (wd / "inventory.json").write_text(json.dumps(inv, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Give buyer enough GOLD.
    append_wallet_event_deduped(
        str(wd),
        event={
            "schema": "wallet_ledger_event_v1",
            "tx_id": "mint_gold",
            "from": "mint",
            "to": "p_buy",
            "amount": {"GOLD": 999},
            "reason": "test_mint",
        },
    )
    bals0 = compute_wallet_balances(str(wd))
    assert int((bals0.get("p_buy") or {}).get("GOLD") or 0) >= 100

    # List offer.
    write_command(
        str(wd),
        "p_sell",
        "HERO_MARKET_LIST",
        {"item_id": "eq_hero_1", "price_gold": 100},
        client_request_id="list1",
    )
    run_tick(str(wd), contract_path=str(contract))

    market = _load_json(wd / "hero_market.json")
    offers = market.get("offers") or []
    assert len(offers) == 1
    offer_id = offers[0]["offer_id"]
    assert offers[0]["status"] == "OPEN"

    # Item must be escrowed (removed from inventory).
    inv2 = _load_json(wd / "inventory.json")
    assert all((it.get("item_id") != "eq_hero_1") for it in (inv2.get("items") or []))

    # Buy offer twice with the same tx id -> idempotent.
    write_command(str(wd), "p_buy", "HERO_MARKET_BUY", {"offer_id": offer_id}, client_request_id="buy1")
    write_command(str(wd), "p_buy", "HERO_MARKET_BUY", {"offer_id": offer_id}, client_request_id="buy1")
    run_tick(str(wd), contract_path=str(contract))

    # Item appears exactly once in buyer inventory.
    inv3 = _load_json(wd / "inventory.json")
    buyer_items = [it for it in (inv3.get("items") or []) if it.get("owner_id") == "p_buy" and it.get("type") == "equipment"]
    assert len([it for it in buyer_items if it.get("key") == "helmet_common"]) == 1

    # GOLD transferred exactly once, with fee routed to sink account.
    bals = compute_wallet_balances(str(wd))
    bal_buy = int((bals.get("p_buy") or {}).get("GOLD") or 0)
    bal_sell = int((bals.get("p_sell") or {}).get("GOLD") or 0)
    bal_treasury = int((bals.get("treasury") or {}).get("GOLD") or 0)
    assert bal_buy == 999 - 100
    assert bal_sell == 90
    assert bal_treasury == 10

    # Offer is CLOSED.
    market2 = _load_json(wd / "hero_market.json")
    off = next(o for o in (market2.get("offers") or []) if o.get("offer_id") == offer_id)
    assert off.get("status") == "SOLD"
