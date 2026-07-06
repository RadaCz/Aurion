"""Patch 726 — Game Balance Probe contract tests."""
from __future__ import annotations
import pytest
from tools.game_balance_probe_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("gb_726")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_gb_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_gb_production_positive_v1(_result):
    assert _c(_result)["production_per_tick_positive"]["ok"], _c(_result)["production_per_tick_positive"]["detail"]


def test_gb_storage_caps_above_stock_v1(_result):
    assert _c(_result)["storage_caps_above_stock"]["ok"], _c(_result)["storage_caps_above_stock"]["detail"]


def test_gb_research_durations_and_costs_v1(_result):
    assert _c(_result)["research_durations_and_costs_defined"]["ok"], _c(_result)["research_durations_and_costs_defined"]["detail"]


def test_gb_build_costs_defined_v1(_result):
    assert _c(_result)["build_costs_defined"]["ok"], _c(_result)["build_costs_defined"]["detail"]


def test_gb_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
