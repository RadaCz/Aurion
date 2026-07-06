"""Contract test for portal_integration_proof_v1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io, pytest.mark.api]

_EXPECTED_STEPS = [
    "api_health",
    "portal_index",
    "game_launcher",
    "guest_start_ref",
    "beta_start",
    "api_game_health",
]


def test_portal_integration_proof_v1(tmp_path: Path) -> None:
    """Portal integration: all 6 steps pass against an ephemeral local server."""
    from tools.portal_integration_proof_v1 import run_proof

    workdir = tmp_path / "wd"
    report_path = tmp_path / "portal_integration_proof_v1.json"

    doc = run_proof(workdir=workdir, report_path=report_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "portal_integration_proof_v1"

    step_names = [s["name"] for s in doc.get("steps") or []]
    for expected in _EXPECTED_STEPS:
        assert expected in step_names, f"Missing portal step: {expected!r}"

    failed = doc.get("failed_steps") or []
    assert failed == [], f"Portal integration steps failed: {failed}"
    assert doc.get("ok") is True
