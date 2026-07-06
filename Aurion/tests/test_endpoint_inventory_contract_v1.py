"""Contract test for endpoint_inventory_contract_v1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_endpoint_inventory_core_endpoints_covered_v1(tmp_path: Path) -> None:
    """All core Game API endpoints are referenced in the test suite."""
    from tools.endpoint_inventory_contract_v1 import run_inventory, CORE_ENDPOINTS

    report_path = tmp_path / "endpoint_inventory_contract_v1.json"
    doc = run_inventory(report_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "endpoint_inventory_contract_v1"

    assert raw["total_endpoints"] >= len(CORE_ENDPOINTS), (
        f"Fewer endpoints found ({raw['total_endpoints']}) than core list ({len(CORE_ENDPOINTS)})"
    )

    uncovered = doc.get("uncovered_core") or []
    assert uncovered == [], (
        f"Core endpoints have no test coverage: {uncovered}\n"
        "Add tests that reference these endpoint paths."
    )
    assert doc.get("ok") is True
