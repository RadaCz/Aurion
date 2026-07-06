"""Patch 737 — Studio QA contract tests."""
from __future__ import annotations
import pytest
from tools.studio_qa_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("qa_737") / "r.json"
    return run_contract(report_path=rp)


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_qa_bundle_verify_importable_v1(_result):
    assert _c(_result)["bundle_verify_importable"]["ok"], _c(_result)["bundle_verify_importable"]["detail"]


def test_qa_criteria_importable_v1(_result):
    assert _c(_result)["criteria_importable"]["ok"], _c(_result)["criteria_importable"]["detail"]


def test_qa_deliverable_trust_importable_v1(_result):
    assert _c(_result)["deliverable_trust_importable"]["ok"], _c(_result)["deliverable_trust_importable"]["detail"]


def test_qa_criteria_callable_v1(_result):
    assert _c(_result)["qa_criteria_callable"]["ok"], _c(_result)["qa_criteria_callable"]["detail"]


def test_qa_forbidden_allowlist_present_v1(_result):
    assert _c(_result)["forbidden_patterns_allowlist_present"]["ok"], _c(_result)["forbidden_patterns_allowlist_present"]["detail"]


def test_qa_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
