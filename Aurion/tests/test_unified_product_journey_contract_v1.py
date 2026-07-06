"""Contract tests for unified_product_journey_contract_v1.

Three functions, each covering a distinct concern:
  1. Step completeness + no-fail gate
  2. Report schema correctness
  3. Cross-system evidence fields
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_EXPECTED_STEPS = [
    "game_health",
    "studio_health",
    "game_new_player",
    "game_tick_register",
    "game_profile",
    "game_map_scan",
    "game_export",
    "studio_catalog",
    "studio_order_create",
    "studio_orders_status",
    "studio_order_verify",
    "journey_proof",
]

_ALLOWED_STATUSES = {"ok", "blocked_missing_public_contract", "skipped_dependency_blocked"}


@pytest.fixture(scope="module")
def _journey_doc(tmp_path_factory):
    from tools.unified_product_journey_contract_v1 import run_local_journey

    game_wd = tmp_path_factory.mktemp("journey_game")
    studio_wd = tmp_path_factory.mktemp("journey_studio")
    report = tmp_path_factory.mktemp("journey_reports") / "journey.json"

    doc = run_local_journey(
        game_workdir=game_wd,
        studio_workdir=studio_wd,
        report_path=report,
    )
    return doc, report


def test_journey_steps_no_fail_v1(_journey_doc):
    """All 12 steps are present and none has step_status='fail'."""
    doc, _ = _journey_doc
    steps = doc.get("steps") or []
    step_names = [s["name"] for s in steps]

    for expected in _EXPECTED_STEPS:
        assert expected in step_names, f"Missing step: {expected!r}"

    for step in steps:
        status = step.get("step_status")
        assert status in _ALLOWED_STATUSES, (
            f"Step {step['name']!r} has unexpected status {status!r}"
        )


def test_journey_report_schema_v1(_journey_doc):
    """Report file exists and has correct schema + required top-level fields."""
    import json

    doc, report = _journey_doc

    assert report.exists(), "Report file was not written"
    raw = json.loads(report.read_text(encoding="utf-8"))

    assert raw.get("schema") == "unified_product_journey_contract_v1"
    assert "ok" in raw
    assert "steps" in raw
    assert "failed_steps" in raw
    assert "cross_system_evidence" in raw
    assert "player_id" in raw
    assert "order_id" in raw

    assert isinstance(raw["steps"], list)
    assert isinstance(raw["failed_steps"], list)
    assert len(raw["steps"]) == len(_EXPECTED_STEPS)


def test_journey_cross_system_evidence_v1(_journey_doc):
    """Cross-system evidence block is populated with non-empty player_id and order_id."""
    doc, _ = _journey_doc

    ev = doc.get("cross_system_evidence") or {}
    assert isinstance(ev, dict), "cross_system_evidence must be a dict"

    assert ev.get("game_export_ok") is True, (
        f"game_export_ok expected True, got {ev.get('game_export_ok')!r}"
    )
    assert ev.get("studio_order_created") is True, (
        f"studio_order_created expected True, got {ev.get('studio_order_created')!r}"
    )
    assert str(ev.get("player_id") or ""), "cross_system_evidence.player_id is empty"
    assert str(ev.get("order_id") or ""), "cross_system_evidence.order_id is empty"
