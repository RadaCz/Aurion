"""Patches 776/778/780/784/785/786/787/790 — Open Beta Candidate Gate + docs."""
from __future__ import annotations
import pytest
from pathlib import Path
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists
from tools.open_beta_candidate_gate_v1 import run_gate

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("obc_790")
    return run_gate(workdir=wd / "runs", report_path=wd / "gate.json")


def _s(r):
    return {x["name"]: x for x in r["steps"]}


def test_obc_unified_product_v1(_result):
    assert _s(_result)["unified_product_alpha_760"]["ok"], _s(_result)["unified_product_alpha_760"]["detail"]


def test_obc_telegram_alpha_v1(_result):
    assert _s(_result)["telegram_alpha_770"]["ok"], _s(_result)["telegram_alpha_770"]["detail"]


def test_obc_security_audit_v1(_result):
    assert _s(_result)["security_audit_777"]["ok"], _s(_result)["security_audit_777"]["detail"]


def test_obc_no_financial_promise_v1(_result):
    assert _s(_result)["no_financial_promise_779"]["ok"], _s(_result)["no_financial_promise_779"]["detail"]


def test_obc_demo_tools_present_v1(_result):
    s = _s(_result)
    assert s["product_demo_runner_784"]["ok"]
    assert s["reset_alpha_state_784"]["ok"]


def test_obc_docs_present_v1(_result):
    s = _s(_result)
    for slug in ("scope_freeze_776", "public_copy_778", "privacy_note_780",
                 "risk_register_786", "qa_checklist_787"):
        assert s[slug]["ok"], f"{slug} missing"


def test_obc_evidence_written_v1(_result):
    assert _s(_result)["evidence_785"]["ok"]


def test_obc_verdict_pass_v1(_result):
    assert _result["verdict"] == "OPEN_BETA_CANDIDATE_PASS", f"failed={_result['failed_steps']}"


def test_obc_cmd_launcher_exists_v1():
    assert root_cmd_exists("RUN_OPEN_BETA_CANDIDATE_GATE.cmd")
    assert "open_beta_candidate_gate_v1.py" in read_root_cmd("RUN_OPEN_BETA_CANDIDATE_GATE.cmd")


def test_obc_scope_freeze_lists_out_of_scope_v1():
    text = (ROOT / "reports" / "OPEN_BETA_SCOPE_FREEZE_776.md").read_text(encoding="utf-8").lower()
    assert "out of scope" in text
    assert "token" in text and "no new scope" in text or "freeze" in text


def test_obc_privacy_note_says_local_only_v1():
    text = (ROOT / "reports" / "DATA_PRIVACY_NOTE_780.md").read_text(encoding="utf-8").lower()
    assert "local demo only" in text
    assert "no real payments" in text
