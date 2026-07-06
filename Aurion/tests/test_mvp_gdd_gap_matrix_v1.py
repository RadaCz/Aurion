"""616 — MVP GDD Gap Matrix: compare implementation reality against GDD items."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_REQUIRED_VERDICTS = {"implemented", "partial", "missing", "blocked", "not_in_scope"}
_KNOWN_IMPLEMENTED = {"village", "resources", "pve_dungeon", "pvp_basic", "research"}


def test_gdd_matrix_report_structure_v1(tmp_path: Path) -> None:
    """Matrix has correct schema, all GDD items present, no unknown verdicts."""
    from tools.mvp_gdd_gap_matrix_v1 import run_matrix, _GDD_ITEMS

    report_path = tmp_path / "mvp_gdd_gap_matrix_v1.json"
    md_path = tmp_path / "MVP_GDD_GAP_MATRIX_616.md"

    doc = run_matrix(report_path, md_path)

    assert report_path.exists(), "JSON report not written"
    assert md_path.exists(), "Markdown report not written"

    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "mvp_gdd_gap_matrix_v1"
    assert raw.get("ok") is True
    assert raw["total_items"] == len(_GDD_ITEMS)

    matrix_ids = {row["id"] for row in raw["matrix"]}
    for item in _GDD_ITEMS:
        assert item["id"] in matrix_ids, f"GDD item {item['id']!r} missing from matrix"

    for row in raw["matrix"]:
        assert row["verdict"] in _REQUIRED_VERDICTS, (
            f"Unknown verdict {row['verdict']!r} for item {row['id']!r}"
        )


def test_gdd_matrix_core_items_implemented_v1(tmp_path: Path) -> None:
    """Core GDD items (village, dungeon, pvp, research) must be at least partial."""
    from tools.mvp_gdd_gap_matrix_v1 import run_matrix

    report_path = tmp_path / "mvp_gdd_gap_matrix_v1.json"
    md_path = tmp_path / "MVP_GDD_GAP_MATRIX_616.md"

    doc = run_matrix(report_path, md_path)
    matrix = {row["id"]: row for row in doc["matrix"]}

    not_implemented = []
    for item_id in _KNOWN_IMPLEMENTED:
        row = matrix.get(item_id)
        if row and row["verdict"] == "missing":
            not_implemented.append(item_id)

    assert not_implemented == [], (
        f"Core GDD items report as 'missing': {not_implemented}\n"
        "These must be at least 'partial' — check implementation."
    )
