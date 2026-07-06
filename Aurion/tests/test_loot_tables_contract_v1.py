from __future__ import annotations

import json
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_loot_tables_contract_v1_exists_and_schema() -> None:
    rr = _repo_root()
    p = rr / "game" / "contracts" / "game_loot_tables_contract_v1.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    assert isinstance(obj, dict)
    assert obj.get("schema") == "game_loot_tables_contract_v1"
    assert isinstance(obj.get("dungeon_tier_order"), list) and len(obj.get("dungeon_tier_order")) > 0
