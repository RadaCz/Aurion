from __future__ import annotations

from pathlib import Path


def _pick_hero_template_key(repo_root: Path) -> str:
    import json

    doc = json.loads((repo_root / "game" / "content" / "gear_v1.json").read_text(encoding="utf-8"))
    if isinstance(doc, dict):
        # Current shape: gear_templates is a list of template dicts with "id".
        gts = doc.get("gear_templates")
        if isinstance(gts, list) and len(gts) > 0:
            ids = []
            for t in gts:
                if isinstance(t, dict):
                    tid = str(t.get("id") or "")
                    if tid:
                        ids.append(tid)
            if ids:
                return sorted(ids)[0]

        # Legacy shapes (kept for back-compat in tests).
        templates = doc.get("templates")
        if isinstance(templates, dict) and len(templates) > 0:
            return sorted(str(k) for k in templates.keys())[0]
        equipment = doc.get("equipment")
        if isinstance(equipment, dict) and len(equipment) > 0:
            return sorted(str(k) for k in equipment.keys())[0]

    raise AssertionError("No hero gear templates in gear_v1.json")



def test_hero_market_settlement_conserves_gold_v1(tmp_path: Path) -> None:
    """Listing+buying must conserve total GOLD supply (including sink)."""
    from game.mvp.hero_market_mvp_v1 import list_hero_gear_offer, buy_hero_gear_offer
    from game.mvp.wallet import append_wallet_event_deduped, compute_wallet_balances

    import json

    repo_root = Path(__file__).resolve().parents[1]
    hero_key = _pick_hero_template_key(repo_root)

    # Setup inventory with one hero gear item owned by seller.
    inv_doc = {
        "schema": "inventory_v1",
        "items": [
            {
                "item_id": "item_hero_1",
                "type": "equipment",
                "key": hero_key,
                "owner_id": "seller",
                "rarity": "common",
                "rng_stats": {},
            }
        ],
        "equipped": {},
    }

    (tmp_path / "inventory.json").write_text(json.dumps(inv_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Mint GOLD to buyer and seller (deterministic tx ids).
    append_wallet_event_deduped(
        workdir=str(tmp_path),
        event={
            "schema": "wallet_event_v1",
            "tx_id": "mint|buyer",
            "tick": 0,
            "from": "mint",
            "to": "buyer",
            "amount": {"GOLD": 100},
            "reason": "test",
        },
    )
    append_wallet_event_deduped(
        workdir=str(tmp_path),
        event={
            "schema": "wallet_event_v1",
            "tx_id": "mint|seller",
            "tick": 0,
            "from": "mint",
            "to": "seller",
            "amount": {"GOLD": 0},
            "reason": "test",
        },
    )

    b0 = compute_wallet_balances(str(tmp_path))
    total0 = sum(int(v) for v in b0.get("GOLD", {}).values())

    applied, res = list_hero_gear_offer(
        workdir=str(tmp_path),
        seller_id="seller",
        item_id="item_hero_1",
        price_gold=10,
        tick=1,
        tx_id="tx_list",
        repo_root=repo_root,
        inv_doc=inv_doc,
        write_json_cb=lambda p, o: Path(p).write_text(json.dumps(o, indent=2, sort_keys=True) + "\n", encoding="utf-8"),
    )
    assert applied is True
    offer_id = str(res.get("offer_id"))
    assert offer_id

    applied, res = buy_hero_gear_offer(
        workdir=str(tmp_path),
        buyer_id="buyer",
        offer_id=offer_id,
        tick=2,
        tx_id="tx_buy",
        inv_doc=inv_doc,
        write_json_cb=lambda p, o: Path(p).write_text(json.dumps(o, indent=2, sort_keys=True) + "\n", encoding="utf-8"),
    )
    assert applied is True

    b1 = compute_wallet_balances(str(tmp_path))
    total1 = sum(int(v) for v in b1.get("GOLD", {}).values())

    assert total1 == total0
