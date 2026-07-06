"""Patch 672 — Studio SaaS Matrix hard gate tests."""
from __future__ import annotations
import pytest
from tools.studio_saas_matrix_v1 import run_matrix


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("saas_matrix_671")
    rp = wd / "studio_saas_matrix_671.json"
    return run_matrix(workdir=wd / "runs", report_path=rp)


def test_saas_matrix_admin_html_exists_v1(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["admin_html_exists"]["ok"], slugs["admin_html_exists"]["failed_checks"]


def test_saas_matrix_receipt_has_sha256_v1(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["receipt_html_has_sha256"]["ok"], slugs["receipt_html_has_sha256"]["failed_checks"]


def test_saas_matrix_products_get_started_v1(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["products_html_get_started"]["ok"], slugs["products_html_get_started"]["failed_checks"]


def test_saas_matrix_catalog_json_valid_v1(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["catalog_json_valid"]["ok"], slugs["catalog_json_valid"]["failed_checks"]


def test_saas_matrix_studio_saas_contract_v1(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["661_studio_saas"]["ok"], slugs["661_studio_saas"]["failed_checks"]


def test_saas_matrix_payment_stub_contract_v1(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["667_payment_stub"]["ok"], slugs["667_payment_stub"]["failed_checks"]


def test_saas_matrix_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_slugs']}"
