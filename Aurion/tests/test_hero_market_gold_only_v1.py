from __future__ import annotations

from pathlib import Path


def test_hero_market_gold_only_v1(tmp_path: Path) -> None:
    """Buying must fail-closed if offer price is not GOLD."""
    from game.mvp.hero_market_mvp_v1 import buy_hero_gear_offer

    workdir = tmp_path

    # Minimal inventory (buyer has no items; market offer is already escrowed).
    inv = {"schema": "inventory_v1", "items": []}
    (workdir / "inventory.json").write_text("{\n  \"schema\": \"inventory_v1\",\n  \"items\": []\n}\n", encoding="utf-8")

    # Minimal market doc with a bad currency.
    mdoc = {
        "schema": "hero_market_v1",
        "schema_version": 1,
        "seq": 1,
        "offers": [
            {
                "offer_id": "offer_1",
                "seller_id": "seller",
                "status": "OPEN",
                "listed_tick": 0,
                "list_tx_id": "tx_list",
                "price": {"currency": "WOOD", "amount": 10},
                "escrow_snapshot": {"item_id": "item_1", "key": "does_not_matter", "type": "equipment", "owner_id": "__escrow__"},
            }
        ],
    }
    import json

    (workdir / "hero_market.json").write_text(json.dumps(mdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    applied, res = buy_hero_gear_offer(
        workdir=str(workdir),
        buyer_id="buyer",
        offer_id="offer_1",
        tick=1,
        tx_id="tx_buy",
        inv_doc=inv,
        write_json_cb=lambda p, o: Path(p).write_text(json.dumps(o, indent=2, sort_keys=True) + "\n", encoding="utf-8"),
    )
    assert applied is False
    assert isinstance(res, dict)
    assert res.get("reason") == "hero_market_bad_currency"
