"""Patch 712 — Building Queue v2 contract tests."""
from __future__ import annotations
import pytest
from tools.building_queue_v2_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("bq_712")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_bq_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_bq_build_section_present_v1(_result):
    assert _c(_result)["build_section_present"]["ok"], _c(_result)["build_section_present"]["detail"]


def test_bq_queue_preview_present_v1(_result):
    assert _c(_result)["queue_preview_present"]["ok"], _c(_result)["queue_preview_present"]["detail"]


def test_bq_active_has_finish_tick_v1(_result):
    assert _c(_result)["active_has_finish_tick"]["ok"], _c(_result)["active_has_finish_tick"]["detail"]


def test_bq_build_start_wired_v1(_result):
    assert _c(_result)["build_start_wired"]["ok"], _c(_result)["build_start_wired"]["detail"]


def test_bq_build_writes_lar_v1(_result):
    assert _c(_result)["build_writes_lar"]["ok"], _c(_result)["build_writes_lar"]["detail"]


def test_bq_lar_has_human_fields_v1(_result):
    assert _c(_result)["lar_has_human_fields"]["ok"], _c(_result)["lar_has_human_fields"]["detail"]


def test_bq_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
