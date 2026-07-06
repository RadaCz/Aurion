"""Patch 739 — Studio Payment v2 contract tests."""
from __future__ import annotations
import pytest
from tools.studio_payment_v2_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("pay_739")
    return run_contract(workdir=wd / "work", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_pay_registry_has_stub_and_real_v1(_result):
    assert _c(_result)["registry_has_stub_and_real_adapters"]["ok"], _c(_result)["registry_has_stub_and_real_adapters"]["detail"]


def test_pay_stub_deterministic_paid_v1(_result):
    assert _c(_result)["stub_payment_deterministic_paid"]["ok"], _c(_result)["stub_payment_deterministic_paid"]["detail"]


def test_pay_lifecycle_gates_present_v1(_result):
    assert _c(_result)["payment_lifecycle_gates_present"]["ok"], _c(_result)["payment_lifecycle_gates_present"]["detail"]


def test_pay_demo_full_distinct_v1(_result):
    assert _c(_result)["demo_and_full_criteria_distinct"]["ok"], _c(_result)["demo_and_full_criteria_distinct"]["detail"]


def test_pay_no_thirdparty_sdk_v1(_result):
    assert _c(_result)["payments_no_thirdparty_sdk"]["ok"], _c(_result)["payments_no_thirdparty_sdk"]["detail"]


def test_pay_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
