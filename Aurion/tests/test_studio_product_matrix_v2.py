"""Patch 742 — Studio Product Matrix v2 tests."""
from __future__ import annotations
import pytest
from tools.studio_product_matrix_v2 import run_matrix


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("spm_742")
    return run_matrix(workdir=wd / "runs", report_path=wd / "m.json")


def _s(r):
    return {x["slug"]: x for x in r["results"]}


def test_spm_catalog_priced_v1(_result):
    assert _s(_result)["catalog_products_priced"]["ok"]


def test_spm_admin_present_v1(_result):
    assert _s(_result)["admin_page_present"]["ok"]


def test_spm_validation_733_v1(_result):
    assert _s(_result)["validation_733"]["ok"], _s(_result)["validation_733"].get("failed_checks")


def test_spm_qa_737_v1(_result):
    assert _s(_result)["qa_737"]["ok"], _s(_result)["qa_737"].get("failed_checks")


def test_spm_payment_739_v1(_result):
    assert _s(_result)["payment_739"]["ok"], _s(_result)["payment_739"].get("failed_checks")


def test_spm_saas_journey_661_v1(_result):
    assert _s(_result)["saas_journey_661"]["ok"], _s(_result)["saas_journey_661"].get("failed_checks")


def test_spm_verdict_pass_v1(_result):
    assert _result["verdict"] == "STUDIO_PRODUCT_MATRIX_PASS", f"failed={_result['failed_slugs']}"
