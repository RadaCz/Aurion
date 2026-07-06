from pathlib import Path
import json

import pytest

from game.mvp.metrics import day_id_from_tick, key_tier_from_item_id
from game.mvp.minting import mint_items
from game.mvp.items import spend_items, ensure_items_doc
from game.mvp.item_market import accept_offer, ItemMarketError
from game.mvp.wallet import append_wallet_event_deduped


def _write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_day_id_and_key_tier_mapping(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write_json(wd / "world_config.json", {"schema": "world_config_v1", "metrics": {"day_len": 1000}})

    assert day_id_from_tick(str(wd), tick=0) == 0
    assert day_id_from_tick(str(wd), tick=999) == 0
    assert day_id_from_tick(str(wd), tick=1000) == 1

    assert key_tier_from_item_id("key/dungeon_t2") == "t2"
    assert key_tier_from_item_id("dungeon_key_tier_3") == "t3"
    assert key_tier_from_item_id("book/basic") is None


def test_keys_stats_ssot_mint_spend_trade(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 1, "stats": {}})
    _write_json(wd / "world_config.json", {"schema": "world_config_v1", "profile": "custom", "metrics": {"day_len": 1000}})

    r = mint_items(str(wd), player_id="p1", items={"key/dungeon_t2": 2}, source="expedition", source_ref="x", tick=1)
    assert r.get("ok") is True

    w = _read_json(wd / "world.json")
    assert w["stats"]["keys_minted_total"] == 2
    assert w["stats"]["keys_minted_by_tier"]["t2"] == 2

    ensure_items_doc(str(wd))
    s = spend_items(workdir=str(wd), player_id="p1", items={"key/dungeon_t2": 1})
    assert s.get("ok") is True

    w = _read_json(wd / "world.json")
    assert w["stats"]["keys_spent_total"] == 1
    assert w["stats"]["keys_spent_by_tier"]["t2"] == 1

    # Trade 1 key for 1 book via item market.
    mint_items(str(wd), player_id="p2", items={"book/basic": 1}, source="expedition", source_ref="y", tick=1)
    _write_json(
        wd / "item_market.json",
        {
            "schema": "item_market_v0",
            "schema_version": 1,
            "seq": 1,
            "offers": {
                "o1": {
                    "seller_id": "p1",
                    "status": "OPEN",
                    "give": {"key/dungeon_t2": 1},
                    "want": {"book/basic": 1},
                    "want_premium": 0,
                }
            },
        },
    )

    out = accept_offer(str(wd), tick=2, buyer_id="p2", offer_id="o1", client_tx_id="")
    assert out.get("ok") is True

    w = _read_json(wd / "world.json")
    assert w["stats"]["keys_traded_total"] == 1
    assert w["stats"]["keys_traded_by_tier"]["t2"] == 1


def test_item_market_reject_metrics_self_trade(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 1, "stats": {}})
    _write_json(wd / "world_config.json", {"schema": "world_config_v1", "profile": "custom", "metrics": {"day_len": 1000}})

    ensure_items_doc(str(wd))
    mint_items(str(wd), player_id="p1", items={"book/basic": 1}, source="expedition", source_ref="z", tick=1)
    _write_json(
        wd / "item_market.json",
        {
            "schema": "item_market_v0",
            "schema_version": 1,
            "seq": 1,
            "offers": {
                "o2": {
                    "seller_id": "p1",
                    "status": "OPEN",
                    "give": {"book/basic": 1},
                    "want": {},
                    "want_premium": 1,
                }
            },
        },
    )

    with pytest.raises(ItemMarketError):
        accept_offer(str(wd), tick=2, buyer_id="p1", offer_id="o2", client_tx_id="")

    w = _read_json(wd / "world.json")
    assert w["stats"]["self_trade_rejects_total"] == 1


def test_wallet_invariants_no_negative_and_sink(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write_json(
        wd / "world_config.json",
        {"schema": "world_config_v1", "profile": "custom", "wallet": {"sink_accounts": ["sink"], "allow_negative": False}},
    )

    ok = append_wallet_event_deduped(
        str(wd),
        event={"tx_id": "t1", "tick": 1, "reason": "mint", "from": "mint", "to": "p1", "amount": {"premium": 10}},
    )
    assert ok is True

    with pytest.raises(AssertionError):
        append_wallet_event_deduped(
            str(wd),
            event={"tx_id": "t2", "tick": 2, "reason": "pay", "from": "p1", "to": "p2", "amount": {"premium": 15}},
        )

    with pytest.raises(AssertionError):
        append_wallet_event_deduped(
            str(wd),
            event={"tx_id": "t3", "tick": 3, "reason": "bad", "from": "sink", "to": "p1", "amount": {"premium": 1}},
        )
