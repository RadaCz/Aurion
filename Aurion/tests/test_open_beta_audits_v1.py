"""Patches 777 + 779 — Security Audit + No-Financial-Promise gate tests."""
from __future__ import annotations
import pytest
from tools.security_abuse_audit_v1 import run_audit
from tools.no_financial_promise_gate_v1 import run_gate as fin_gate


@pytest.fixture(scope="module")
def _audit(tmp_path_factory):
    rp = tmp_path_factory.mktemp("sec_777") / "r.json"
    return run_audit(report_path=rp)


@pytest.fixture(scope="module")
def _fin(tmp_path_factory):
    rp = tmp_path_factory.mktemp("fin_779") / "r.json"
    return fin_gate(report_path=rp)


def _c(r):
    return {c["name"]: c for c in r["checks"]}


# --- 777 security ---

def test_sec_path_policy_importable_v1(_audit):
    assert _c(_audit)["path_policy_importable"]["ok"]


def test_sec_no_eval_exec_v1(_audit):
    assert _c(_audit)["no_eval_exec_in_engine"]["ok"], _c(_audit)["no_eval_exec_in_engine"]["detail"]


def test_sec_no_shell_true_v1(_audit):
    assert _c(_audit)["no_shell_true_in_engine"]["ok"], _c(_audit)["no_shell_true_in_engine"]["detail"]


def test_sec_command_validation_present_v1(_audit):
    assert _c(_audit)["command_payload_validation_present"]["ok"]


def test_sec_gate_tools_guard_writes_v1(_audit):
    assert _c(_audit)["gate_tools_use_write_guard"]["ok"], _c(_audit)["gate_tools_use_write_guard"]["detail"]


def test_sec_verdict_pass_v1(_audit):
    assert _audit["verdict"] == "SECURITY_AUDIT_PASS", f"failed={_audit['failed_checks']}"


# --- 779 financial ---

def test_fin_no_promises_v1(_fin):
    assert _fin["ok"], f"hits={_fin['hits']}"


def test_fin_disclaimer_present_v1(_fin):
    assert _c(_fin)["disclaimer_present"]["ok"]


def test_fin_verdict_pass_v1(_fin):
    assert _fin["verdict"] == "NO_FINANCIAL_PROMISE_PASS"
