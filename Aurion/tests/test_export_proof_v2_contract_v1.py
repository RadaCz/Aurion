"""Patch 728 — Game Export Proof v2 contract tests."""
from __future__ import annotations
import pytest
from tools.export_proof_v2_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("ep_728")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_ep_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_ep_export_responds_v1(_result):
    assert _c(_result)["export_responds"]["ok"], _c(_result)["export_responds"]["detail"]


def test_ep_export_has_world_content_proofs_v1(_result):
    assert _c(_result)["export_has_world_content_proofs"]["ok"], _c(_result)["export_has_world_content_proofs"]["detail"]


def test_ep_export_has_bundle_path_v1(_result):
    assert _c(_result)["export_has_bundle_path"]["ok"], _c(_result)["export_has_bundle_path"]["detail"]


def test_ep_export_artifacts_summarize_world_v1(_result):
    assert _c(_result)["export_artifacts_summarize_world"]["ok"], _c(_result)["export_artifacts_summarize_world"]["detail"]


def test_ep_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
