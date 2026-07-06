"""Contract test for test_quality_matrix_v1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_REQUIRED_CATEGORIES = {"battle", "village", "ui", "ops", "core", "game"}


def test_quality_matrix_report_structure_v1(tmp_path: Path) -> None:
    """Quality matrix report has correct schema, sane counts, and required categories."""
    from tools.test_quality_matrix_v1 import run_matrix

    report_path = tmp_path / "test_quality_matrix_v1.json"
    doc = run_matrix(report_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "test_quality_matrix_v1"
    assert raw.get("ok") is True

    assert raw["total_files"] >= 100, f"Expected ≥100 test files, got {raw['total_files']}"
    assert raw["total_test_functions"] >= 200, f"Expected ≥200 test functions, got {raw['total_test_functions']}"
    assert raw["category_count"] >= 5, f"Expected ≥5 categories, got {raw['category_count']}"

    found_cats = {row["category"] for row in raw["categories"]}
    missing = _REQUIRED_CATEGORIES - found_cats
    assert missing == set(), f"Required categories missing from matrix: {missing}"
