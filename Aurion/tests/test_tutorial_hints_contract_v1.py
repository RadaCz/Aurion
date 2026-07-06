"""Patch 723 — Tutorial Hints contract tests."""
from __future__ import annotations
import pytest
from tools.tutorial_hints_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("th_723")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_th_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_th_suggested_action_has_cta_v1(_result):
    assert _c(_result)["suggested_action_has_runnable_cta"]["ok"], _c(_result)["suggested_action_has_runnable_cta"]["detail"]


def test_th_tile_next_action_has_cta_v1(_result):
    assert _c(_result)["tile_next_action_has_cta"]["ok"], _c(_result)["tile_next_action_has_cta"]["detail"]


def test_th_progress_pressure_present_v1(_result):
    assert _c(_result)["progress_pressure_present"]["ok"], _c(_result)["progress_pressure_present"]["detail"]


def test_th_lar_next_hint_nonempty_v1(_result):
    assert _c(_result)["lar_next_hint_nonempty"]["ok"], _c(_result)["lar_next_hint_nonempty"]["detail"]


def test_th_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
