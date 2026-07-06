"""Patch 733 — Studio Requirements Validator contract tests."""
from __future__ import annotations
import pytest
from tools.studio_requirements_validator_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("req_733")
    return run_contract(workdir=wd / "studio", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_req_template_order_validates_clean_v1(_result):
    assert _c(_result)["template_order_validates_clean"]["ok"], _c(_result)["template_order_validates_clean"]["detail"]


def test_req_rejects_non_object_v1(_result):
    assert _c(_result)["rejects_non_object"]["ok"], _c(_result)["rejects_non_object"]["detail"]


def test_req_rejects_missing_order_id_v1(_result):
    assert _c(_result)["rejects_missing_order_id"]["ok"], _c(_result)["rejects_missing_order_id"]["detail"]


def test_req_rejects_missing_order_data_v1(_result):
    assert _c(_result)["rejects_missing_order_data"]["ok"], _c(_result)["rejects_missing_order_data"]["detail"]


def test_req_rejects_missing_specs_v1(_result):
    assert _c(_result)["rejects_missing_specs"]["ok"], _c(_result)["rejects_missing_specs"]["detail"]


def test_req_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
