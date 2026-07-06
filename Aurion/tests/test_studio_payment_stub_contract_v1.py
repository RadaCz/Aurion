"""Patch 668 — Studio Payment Stub Contract tests."""
from __future__ import annotations
import pytest
from tools.studio_payment_stub_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("pay_stub_667")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "work", report_path=rp)


def test_payment_adapters_importable_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["payment_adapters_importable"]["ok"], chk["payment_adapters_importable"]["detail"]


def test_payment_has_file_based_stub_adapter_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["has_file_based_stub_adapter"]["ok"], chk["has_file_based_stub_adapter"]["detail"]


def test_payment_stub_process_returns_paid_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["stub_adapter_process_returns_paid"]["ok"], chk["stub_adapter_process_returns_paid"]["detail"]


def test_payment_stub_is_deterministic_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["stub_adapter_is_deterministic"]["ok"], chk["stub_adapter_is_deterministic"]["detail"]


def test_payment_package_has_init_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["payments_package_has_init"]["ok"], chk["payments_package_has_init"]["detail"]
