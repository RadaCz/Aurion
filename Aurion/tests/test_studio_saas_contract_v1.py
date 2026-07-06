"""Patch 662 — Studio SaaS Contract tests."""
from __future__ import annotations
import pytest
from tools.studio_saas_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("studio_saas_661")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "studio_wd", report_path=rp)


def test_studio_saas_server_healthy_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["studio_server_healthy"]["ok"], chk["studio_server_healthy"]["detail"]


def test_studio_saas_catalog_returns_products_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["catalog_returns_products"]["ok"], chk["catalog_returns_products"]["detail"]


def test_studio_saas_featured_product_has_pricing_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["featured_product_has_pricing"]["ok"], chk["featured_product_has_pricing"]["detail"]


def test_studio_saas_order_intake_creates_order_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["order_intake_creates_order"]["ok"], chk["order_intake_creates_order"]["detail"]


def test_studio_saas_order_status_endpoint_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["order_status_endpoint_works"]["ok"], chk["order_status_endpoint_works"]["detail"]


def test_studio_saas_demo_stage_structured_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["demo_stage_responds_structured"]["ok"], chk["demo_stage_responds_structured"]["detail"]


def test_studio_saas_payment_stub_structured_v1(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["payment_stub_responds_structured"]["ok"], chk["payment_stub_responds_structured"]["detail"]
