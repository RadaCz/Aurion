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



def test_hero_market_cancel_returns_item_v1(tmp_path: Path) -> None:
    from game.mvp.hero_market_mvp_v1 import list_hero_gear_offer, cancel_hero_gear_offer

    import json

    repo_root = Path(__file__).resolve().parents[1]
    hero_key = _pick_hero_template_key(repo_root)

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
    offer_id = str(res.get("offer_id") or "")
    assert offer_id

    applied, res = cancel_hero_gear_offer(
        workdir=str(tmp_path),
        seller_id="seller",
        offer_id=offer_id,
        tick=2,
        tx_id="tx_cancel",
        inv_doc=inv_doc,
        write_json_cb=lambda p, o: Path(p).write_text(json.dumps(o, indent=2, sort_keys=True) + "\n", encoding="utf-8"),
    )
    assert applied is True

    inv2 = json.loads((tmp_path / "inventory.json").read_text(encoding="utf-8"))
    items = inv2.get("items") if isinstance(inv2, dict) else []
    assert any(isinstance(it, dict) and it.get("item_id") == "item_hero_1" and it.get("owner_id") == "seller" for it in items)

    m = json.loads((tmp_path / "hero_market.json").read_text(encoding="utf-8"))
    offers = m.get("offers") if isinstance(m, dict) else []
    off = None
    for o in offers:
        if isinstance(o, dict) and str(o.get("offer_id") or "") == offer_id:
            off = o
            break
    assert isinstance(off, dict)
    assert off.get("status") == "CANCELLED"
    assert off.get("cancel_tx_id") == "tx_cancel"
