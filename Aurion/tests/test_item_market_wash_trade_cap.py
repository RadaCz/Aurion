from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.item_market import ItemMarketError, accept_offer, create_offer
from game.mvp.items import add_items, ensure_items_doc
from game.mvp.tick_runner import init_workdir


def _write_world_config(wd: Path) -> None:
    cfg = {
        "schema": "world_config_v1",
        "item_market": {
            "offer_ttl_ticks": 200,
            "fail_closed_journal": True,
            "tradeable_prefixes": ["book/"],
            "non_tradeable_prefixes": [],
            "max_trades_per_pair_per_day": 1,
            "settlement_currency": "premium",
            "premium_fee_bp": 0,
            "premium_fee_min": 0,
        },
        "metrics": {"day_len": 1000},
    }
    (wd / "world_config.json").write_text(json.dumps(cfg, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def test_item_market_wash_trade_cap_rejects_second_trade_same_day(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    _write_world_config(wd)

    ensure_items_doc(str(wd))
    # Seed inventories with tradeable books.
    add_items(workdir=str(wd), player_id="a", items={"book/trade_path_a": 2})
    add_items(workdir=str(wd), player_id="b", items={"book/tradeable_path_b": 2})

    # Trade #1 (allowed).
    o1 = create_offer(workdir=str(wd), tick=1, player_id="a", give={"book/trade_path_a": 1}, want={"book/tradeable_path_b": 1}, want_premium=0, client_tx_id="o1")
    assert o1.get("ok") is True
    r1 = accept_offer(workdir=str(wd), tick=2, buyer_id="b", offer_id=str(o1.get("offer_id")), client_tx_id="t1")
    assert r1.get("ok") is True

    # Trade #2 same pair same day must reject.
    o2 = create_offer(workdir=str(wd), tick=3, player_id="a", give={"book/trade_path_a": 1}, want={"book/tradeable_path_b": 1}, want_premium=0, client_tx_id="o2")
    assert o2.get("ok") is True
    with pytest.raises(ItemMarketError) as ei:
        accept_offer(workdir=str(wd), tick=4, buyer_id="b", offer_id=str(o2.get("offer_id")), client_tx_id="t2")
    assert ei.value.code == "wash_trade_cap"
