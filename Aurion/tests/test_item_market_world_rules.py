from __future__ import annotations

from pathlib import Path

import pytest

from game.mvp.item_market import ItemMarketError, accept_offer, create_offer
from game.mvp.items import add_items, ensure_items_doc
from game.mvp.tick_runner import init_workdir


def test_item_market_offer_expires_and_rejects(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1)
    ensure_items_doc(str(tmp_path))
    (tmp_path / "ops").mkdir(parents=True, exist_ok=True)

    # Give inventories so the trade can be attempted.
    add_items(workdir=str(tmp_path), player_id="alice", items={"key/dungeon_t2": 2})
    add_items(workdir=str(tmp_path), player_id="bob", items={"book/basic": 2})

    # Default item_market.offer_ttl_ticks in world_config is 200; override to 1 for this test.
    cfg_p = tmp_path / "world_config.json"
    cfg_p.write_text('{"item_market": {"offer_ttl_ticks": 1, "fail_closed_journal": true}}', encoding="utf-8")

    off = create_offer(str(tmp_path), tick=0, player_id="alice", give={"key/dungeon_t2": 1}, want={"book/basic": 1}, client_tx_id="a_off")
    oid = str(off.get("offer_id") or "")
    assert oid

    # tick 1 is already >= created_tick + ttl => expired
    with pytest.raises(ItemMarketError) as e:
        accept_offer(str(tmp_path), tick=1, buyer_id="bob", offer_id=oid, client_tx_id="b_acc")
    assert e.value.code == "offer_expired"


def test_item_market_idempotent_accept_via_journal(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1)
    ensure_items_doc(str(tmp_path))
    (tmp_path / "ops").mkdir(parents=True, exist_ok=True)

    add_items(workdir=str(tmp_path), player_id="alice", items={"key/dungeon_t2": 2})
    add_items(workdir=str(tmp_path), player_id="bob", items={"book/basic": 2})

    # Ensure fail-closed journal is enabled.
    cfg_p = tmp_path / "world_config.json"
    cfg_p.write_text('{"item_market": {"offer_ttl_ticks": 50, "fail_closed_journal": true}}', encoding="utf-8")

    off = create_offer(str(tmp_path), tick=0, player_id="alice", give={"key/dungeon_t2": 1}, want={"book/basic": 1}, client_tx_id="a_off")
    oid = str(off.get("offer_id") or "")
    assert oid

    r1 = accept_offer(str(tmp_path), tick=0, buyer_id="bob", offer_id=oid, client_tx_id="b_acc_1")
    assert r1.get("ok") is True
    assert r1.get("trade_id")

    # Retry with same tx id should return idempotent result (even though offer is TAKEN)
    r2 = accept_offer(str(tmp_path), tick=1, buyer_id="bob", offer_id=oid, client_tx_id="b_acc_1")
    assert r2.get("ok") is True
    assert r2.get("idempotent") is True
    assert r2.get("trade_id") == r1.get("trade_id")
