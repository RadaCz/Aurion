"""Patch 713 — Research Progression contract tests."""
from __future__ import annotations
import pytest
from tools.research_progression_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("rp_713")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_rp_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_rp_options_with_cost_and_duration_v1(_result):
    assert _c(_result)["research_options_with_cost_and_duration"]["ok"], _c(_result)["research_options_with_cost_and_duration"]["detail"]


def test_rp_start_wired_v1(_result):
    assert _c(_result)["research_start_wired"]["ok"], _c(_result)["research_start_wired"]["detail"]


def test_rp_lar_has_human_fields_v1(_result):
    assert _c(_result)["lar_has_human_fields"]["ok"], _c(_result)["lar_has_human_fields"]["detail"]


def test_rp_clock_visible_after_start_v1(_result):
    assert _c(_result)["research_clock_visible_after_start"]["ok"], _c(_result)["research_clock_visible_after_start"]["detail"]


def test_rp_surface_stable_v1(_result):
    assert _c(_result)["research_surface_stable_across_ticks"]["ok"], _c(_result)["research_surface_stable_across_ticks"]["detail"]


def test_rp_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
