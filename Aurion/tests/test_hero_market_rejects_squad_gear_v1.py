from __future__ import annotations

from pathlib import Path


def test_hero_market_rejects_squad_gear_v1(tmp_path: Path) -> None:
    """Hero market listing must reject non-HERO gear (e.g. squad gear)."""
    from game.mvp.hero_market_mvp_v1 import list_hero_gear_offer

    import json

    repo_root = Path(__file__).resolve().parents[1]
    squad_path = repo_root / "game" / "content" / "items" / "gear_v1.json"
    doc = json.loads(squad_path.read_text(encoding="utf-8"))
    gear_map = doc.get("gear") if isinstance(doc, dict) else {}
    assert isinstance(gear_map, dict) and len(gear_map) > 0
    squad_key = sorted(gear_map.keys())[0]

    inv_doc = {
        "schema": "inventory_v1",
        "items": [
            {
                "item_id": "item_squad_1",
                "type": "equipment",
                "key": squad_key,
                "owner_id": "p1",
                "rarity": "common"
            }
        ],
        "equipped": {},
    }

    applied, res = list_hero_gear_offer(
        workdir=str(tmp_path),
        repo_root=repo_root,
        seller_id="p1",
        item_id="item_squad_1",
        price_gold=10,
        tick=1,
        tx_id="tx_list",
        inv_doc=inv_doc,
        write_json_cb=lambda p, o: Path(p).write_text(json.dumps(o, indent=2, sort_keys=True) + "\n", encoding="utf-8"),
    )

    assert applied is False
    assert isinstance(res, dict)
    assert res.get("reason") in {"hero_market_item_not_hero_gear", "hero_market_bad_item", "hero_market_forbidden_item_class"}
