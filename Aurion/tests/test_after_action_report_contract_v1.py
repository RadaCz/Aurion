"""613 — After-Action Report Contract: every player action produces a readable result."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io, pytest.mark.api]


def test_after_action_report_runs_without_exception_v1(tmp_path: Path) -> None:
    """Sequence runs without exception; report written; either ok or gap documented."""
    from tools.after_action_report_contract_v1 import run_contract

    workdir = tmp_path / "wd"
    report_path = tmp_path / "after_action.json"
    gap_path = tmp_path / "gap.md"

    doc = run_contract(workdir=workdir, report_path=report_path, gap_path=gap_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "after_action_report_contract_v1"
    assert str(raw.get("player_id") or ""), "player_id not set"

    assert raw.get("ok") is True, (
        f"After-action report not ok — required_fields_missing={raw.get('required_fields_missing')}\n"
        f"surfaces_probed={raw.get('surfaces_probed')}"
    )
    assert raw.get("required_fields_missing") == [], (
        f"Required fields still missing: {raw.get('required_fields_missing')}"
    )
    assert isinstance(raw.get("surfaces_probed"), list)
    assert len(raw["surfaces_probed"]) >= 2, (
        f"Expected at least 2 surfaces probed (need command_response + last_action_report), got: {raw.get('surfaces_probed')}"
    )


def test_after_action_report_surfaces_last_action_endpoint_v1(tmp_path: Path) -> None:
    """After-action contract probes last_action_report endpoint and reports ok=True."""
    from tools.after_action_report_contract_v1 import run_contract

    workdir = tmp_path / "wd"
    report_path = tmp_path / "after_action.json"
    gap_path = tmp_path / "gap.md"

    doc = run_contract(workdir=workdir, report_path=report_path, gap_path=gap_path)

    assert "last_action_report" in (doc.get("surfaces_probed") or []), (
        "last_action_report endpoint not included in surfaces_probed"
    )
    assert "command_response" in (doc.get("surfaces_probed") or []), (
        "command_response not included in surfaces_probed"
    )
