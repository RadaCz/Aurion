"""market_npc_offer_v1: deterministic NPC trader + player create suggestion."""

from game.mvp.market_npc_offer_v1 import (
    NPC_TRADER_ID,
    ensure_npc_trader_offer,
    find_npc_open_offer,
    npc_trade_rates,
    suggest_player_create_offer,
)


def test_npc_trade_rates_deterministic():
    a = npc_trade_rates(world_seed=1)
    b = npc_trade_rates(world_seed=1)
    assert a == b
    give, want = a
    assert give.get("clay") and want.get("wood")


def test_suggest_player_create_requires_wood():
    assert suggest_player_create_offer({"wood": 10}) is None
    pair = suggest_player_create_offer({"wood": 200, "clay": 50})
    assert pair is not None
    give, get = pair
    assert give.get("wood") and get.get("clay")


def test_ensure_npc_trader_offer_idempotent(tmp_path):
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "world.json").write_text('{"schema":"world_v0","tick":1,"seed":1}\n', encoding="utf-8")
    oid1 = ensure_npc_trader_offer(str(wd), world_seed=1)
    oid2 = ensure_npc_trader_offer(str(wd), world_seed=1)
    assert oid1 == oid2
    import json
    mdoc = json.loads((wd / "market.json").read_text(encoding="utf-8"))
    assert find_npc_open_offer(mdoc) == oid1
    off = mdoc["offers"][oid1]
    assert off["creator_id"] == NPC_TRADER_ID
    assert off["status"] == "OPEN"
