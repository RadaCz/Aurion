"""Patch 710 — Closed Alpha 1.1 Gate tests."""
from __future__ import annotations
import pytest
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists
from tools.closed_alpha_1_1_gate_v1 import run_gate


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("ca11_710")
    return run_gate(workdir=wd / "runs", report_path=wd / "gate.json")


def test_ca11_schema_and_verdict_v1(_result):
    assert _result["schema"] == "closed_alpha_1_1_gate_v1"
    assert _result["verdict"] in ("CLOSED_ALPHA_1_1_PASS", "CLOSED_ALPHA_1_1_FAIL")


def test_ca11_feedback_intake_v1(_result):
    s = {x["name"]: x for x in _result["steps"]}
    assert s["feedback_intake_701"]["ok"], s["feedback_intake_701"]["detail"]


def test_ca11_regression_lock_v1(_result):
    s = {x["name"]: x for x in _result["steps"]}
    assert s["regression_lock_702"]["ok"], s["regression_lock_702"]["detail"]


def test_ca11_alpha_reset_v1(_result):
    s = {x["name"]: x for x in _result["steps"]}
    assert s["alpha_reset_703"]["ok"], s["alpha_reset_703"]["detail"]


def test_ca11_operator_runbook_v1(_result):
    s = {x["name"]: x for x in _result["steps"]}
    assert s["operator_runbook_704"]["ok"], s["operator_runbook_704"]["detail"]


def test_ca11_tester_guide_v1(_result):
    s = {x["name"]: x for x in _result["steps"]}
    assert s["tester_guide_705"]["ok"], s["tester_guide_705"]["detail"]


def test_ca11_known_limitations_v1(_result):
    s = {x["name"]: x for x in _result["steps"]}
    assert s["known_limitations_706"]["ok"], s["known_limitations_706"]["detail"]


def test_ca11_evidence_dashboard_v1(_result):
    s = {x["name"]: x for x in _result["steps"]}
    assert s["evidence_dashboard_707"]["ok"], s["evidence_dashboard_707"]["detail"]


def test_ca11_layer_separation_v1(_result):
    s = {x["name"]: x for x in _result["steps"]}
    assert s["layer_separation_ok"]["ok"], s["layer_separation_ok"]["detail"]


def test_ca11_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_steps']}"


def test_ca11_cmd_launcher_exists_v1():
    assert root_cmd_exists("RUN_CLOSED_ALPHA_1_1_GATE.cmd")
    assert "closed_alpha_1_1_gate_v1.py" in read_root_cmd("RUN_CLOSED_ALPHA_1_1_GATE.cmd")
