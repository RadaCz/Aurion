"""Patches 743 + 744 + 745 — Studio Alpha Gate, evidence, and scenario tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.studio_alpha_gate_v1 import run_gate

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("sag_745")
    return run_gate(workdir=wd / "runs", report_path=wd / "gate.json")


def _s(r):
    return {x["name"]: x for x in r["steps"]}


def test_sag_product_matrix_v1(_result):
    assert _s(_result)["studio_product_matrix_742"]["ok"], _s(_result)["studio_product_matrix_742"]["detail"]


def test_sag_manual_scenario_present_v1(_result):
    assert _s(_result)["manual_scenario_743"]["ok"]


def test_sag_evidence_pack_written_v1(_result):
    assert _s(_result)["evidence_pack_744"]["ok"]


def test_sag_verdict_pass_v1(_result):
    assert _result["verdict"] == "STUDIO_ALPHA_PASS", f"failed={_result['failed_steps']}"


def test_sag_manual_scenario_doc_exists_v1():
    doc = ROOT / "reports" / "STUDIO_MANUAL_TESTER_SCENARIO_743.md"
    assert doc.exists()
    text = doc.read_text(encoding="utf-8").lower()
    assert "catalog" in text and "receipt" in text


def test_sag_cmd_launcher_exists_v1():
    cmd = ROOT / "cmd_legacy" / "RUN_STUDIO_ALPHA_GATE.cmd"
    assert cmd.exists()
    assert "studio_alpha_gate_v1.py" in cmd.read_text(encoding="utf-8")
