"""Phase F — GDD gap coverage for loot loop + hero/gear/mafia basics."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_LOOT_LOOP_ITEMS = {"crafting_shards", "gear_transformation"}
_MAFIA_ITEM = "mafia"
_HERO_ITEM = "hero"


def test_gdd_loot_loop_items_not_missing_v1(tmp_path):
    from tools.mvp_gdd_gap_matrix_v1 import run_matrix

    doc = run_matrix(tmp_path / "gdd.json", tmp_path / "gdd.md")
    matrix = {row["id"]: row for row in doc["matrix"]}
    missing = [i for i in _LOOT_LOOP_ITEMS if matrix.get(i, {}).get("verdict") == "missing"]
    assert not missing, f"Loot loop GDD items missing: {missing}"


def test_gdd_mafia_and_hero_at_least_partial_v1(tmp_path):
    from tools.mvp_gdd_gap_matrix_v1 import run_matrix

    doc = run_matrix(tmp_path / "gdd2.json", tmp_path / "gdd2.md")
    matrix = {row["id"]: row for row in doc["matrix"]}
    for item_id in (_MAFIA_ITEM, _HERO_ITEM):
        verdict = matrix.get(item_id, {}).get("verdict")
        assert verdict in ("implemented", "partial"), f"{item_id} verdict={verdict!r}"


def test_gear_squad_contract_module_exists():
    assert (ROOT / "tests" / "test_gear_squad_contract_v1.py").is_file()
    assert (ROOT / "tests" / "test_mafia_basic_contract_v1.py").is_file()
