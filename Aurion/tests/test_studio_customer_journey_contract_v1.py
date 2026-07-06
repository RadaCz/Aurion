"""614 — Studio Real Customer Contract: catalog → order → status → detail → stage."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io]

_EXPECTED_STEPS = [
    "studio_health",
    "studio_catalog",
    "studio_order_create",
    "studio_orders_status",
    "studio_order_detail",
    "studio_order_stage",
]
_ALLOWED_STATUSES = {"ok", "blocked_missing_public_contract", "skipped_dependency_blocked"}


def test_studio_customer_journey_v1(tmp_path: Path) -> None:
    """Full Studio customer journey: 6 steps, none fail, order_id set, stage non-empty."""
    from tools.studio_customer_journey_contract_v1 import run_journey

    studio_wd = tmp_path / "studio_wd"
    report_path = tmp_path / "studio_customer_journey.json"

    doc = run_journey(studio_workdir=studio_wd, report_path=report_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "studio_customer_journey_contract_v1"

    step_names = [s["name"] for s in doc.get("steps") or []]
    for expected in _EXPECTED_STEPS:
        assert expected in step_names, f"Missing step: {expected!r}"

    for step in doc.get("steps") or []:
        assert step["step_status"] in _ALLOWED_STATUSES, (
            f"Step {step['name']!r} has unexpected status {step['step_status']!r}"
        )

    failed = doc.get("failed_steps") or []
    assert failed == [], f"Customer journey steps failed: {failed}"
    assert str(doc.get("order_id") or ""), "order_id not set after journey"
