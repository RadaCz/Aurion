"""640 — Closed Alpha Candidate Gate: full 6-step sequence, verdict CLOSED_ALPHA_CANDIDATE_PASS."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io]

_PASS = "CLOSED_ALPHA_CANDIDATE_PASS"


# NOTE: We intentionally do NOT rebuild TEST_MANIFEST.json from a fixture here.
# Mutating the shared repo manifest during a parallel (`-n auto`) run races with
# test_test_manifest_is_up_to_date_v1 reading the same file. The manifest is kept
# fresh on disk by the build step instead; the gate verifies that frozen state.
_FAIL = "CLOSED_ALPHA_CANDIDATE_FAIL"
_EXPECTED_STEPS = {
    "manifest_up_to_date",
    "beta_readiness_matrix_green",
    "product_demo_run1",
    "demo_state_reset",
    "product_demo_run2",
    "closed_alpha_evidence_pack",
}


# R13-END-post (2026-07-15): the gate spawns child pytest via subprocess;
# racing with other subprocess-heavy tests under -n auto blows CPU + FDs
# and the gate's demo run intermittently times out. heavy_io serializes
# across all xdist workers. Solo run always passes (17/17). Same pattern
# as Round 10-4 boredom_proxy serialization.
@pytest.mark.xdist_group(name="heavy_io")
def test_closed_alpha_gate_passes_v1(tmp_path: Path) -> None:
    """All 6 gate steps pass — verdict CLOSED_ALPHA_CANDIDATE_PASS."""
    from tools.closed_alpha_gate_v1 import run_gate

    doc = run_gate(
        workdir=tmp_path / "gate_wd",
        report_path=tmp_path / "gate.json",
    )

    assert (tmp_path / "gate.json").exists()
    assert doc.get("verdict") == _PASS, (
        f"Gate did not pass. failed={doc.get('failed')}\n"
        + "\n".join(
            f"  {'OK' if s['ok'] else 'FAIL'} {s['name']}: {s['detail']}"
            for s in doc.get("steps", [])
        )
    )
    assert doc.get("ok") is True
    assert doc.get("failed") == []


@pytest.mark.xdist_group(name="heavy_io")
def test_closed_alpha_gate_report_schema_v1(tmp_path: Path) -> None:
    """Report has correct schema and all 6 steps."""
    from tools.closed_alpha_gate_v1 import run_gate

    run_gate(workdir=tmp_path / "gate_wd", report_path=tmp_path / "gate.json")

    raw = json.loads((tmp_path / "gate.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "closed_alpha_gate_v1"
    assert raw.get("verdict") in (_PASS, _FAIL)

    step_names = {s["name"] for s in raw.get("steps", [])}
    missing = _EXPECTED_STEPS - step_names
    assert not missing, f"missing gate steps: {missing}"


@pytest.mark.xdist_group(name="heavy_io")
def test_closed_alpha_gate_manifest_step_v1(tmp_path: Path) -> None:
    """manifest_up_to_date step passes."""
    from tools.closed_alpha_gate_v1 import run_gate

    doc = run_gate(workdir=tmp_path / "gate_wd", report_path=tmp_path / "gate.json")

    manifest_step = next((s for s in doc["steps"] if s["name"] == "manifest_up_to_date"), None)
    assert manifest_step is not None, "manifest_up_to_date step missing"
    assert manifest_step["ok"] is True, f"manifest step failed: {manifest_step['detail']}"


@pytest.mark.xdist_group(name="heavy_io")
def test_closed_alpha_gate_demo_runs_twice_v1(tmp_path: Path) -> None:
    """Both product demo runs (run1 and run2) pass."""
    from tools.closed_alpha_gate_v1 import run_gate

    doc = run_gate(workdir=tmp_path / "gate_wd", report_path=tmp_path / "gate.json")

    run1 = next((s for s in doc["steps"] if s["name"] == "product_demo_run1"), None)
    run2 = next((s for s in doc["steps"] if s["name"] == "product_demo_run2"), None)
    assert run1 and run1["ok"], f"run1 failed: {run1}"
    assert run2 and run2["ok"], f"run2 after reset failed: {run2}"


def test_closed_alpha_gate_cmd_launcher_exists_v1() -> None:
    """RUN_CLOSED_ALPHA_GATE.cmd exists and references closed_alpha_gate_v1.py."""
    assert root_cmd_exists("RUN_CLOSED_ALPHA_GATE.cmd"), "RUN_CLOSED_ALPHA_GATE.cmd missing"
    src = read_root_cmd("RUN_CLOSED_ALPHA_GATE.cmd")
    assert "closed_alpha_gate_v1.py" in src
    assert "CLOSED_ALPHA_CANDIDATE_PASS" in src
