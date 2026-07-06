from __future__ import annotations

import json
from pathlib import Path

from game.gear.gear_law import classify_item_key, load_gear_law_contract


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_loot_tables_blueprints_are_not_direct_gear_keys_v1() -> None:
    rr = _repo_root()
    loot = json.loads((rr / "game" / "content" / "loot_tables_v1.json").read_text(encoding="utf-8"))
    law = load_gear_law_contract(repo_root=rr)

    sb = loot.get("squad_blueprint_drops") if isinstance(loot, dict) else None
    assert isinstance(sb, dict)
    dtt = sb.get("dungeon_tier_tables") if isinstance(sb.get("dungeon_tier_tables"), dict) else None
    assert isinstance(dtt, dict)

    for tier, tbl in dtt.items():
        assert isinstance(tbl, dict)
        bw = tbl.get("blueprint_weights") if isinstance(tbl.get("blueprint_weights"), dict) else None
        assert isinstance(bw, dict) and len(bw) > 0
        for k in bw.keys():
            cls = classify_item_key(key=str(k), repo_root=rr, law=law)
            assert str(cls.get("item_class")) == "UNKNOWN", f"{tier}: blueprint key collides with gear: {k}"
