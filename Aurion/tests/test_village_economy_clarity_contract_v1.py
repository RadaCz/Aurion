"""Patch 711 — Village Economy Clarity contract tests."""
from __future__ import annotations
import pytest
from tools.village_economy_clarity_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("vec_711")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_vec_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_vec_resources_visible_v1(_result):
    assert _c(_result)["resources_visible"]["ok"], _c(_result)["resources_visible"]["detail"]


def test_vec_production_per_tick_visible_v1(_result):
    assert _c(_result)["production_per_tick_visible"]["ok"], _c(_result)["production_per_tick_visible"]["detail"]


def test_vec_storage_caps_visible_v1(_result):
    assert _c(_result)["storage_caps_visible"]["ok"], _c(_result)["storage_caps_visible"]["detail"]


def test_vec_buildings_visible_v1(_result):
    assert _c(_result)["buildings_with_levels_visible"]["ok"], _c(_result)["buildings_with_levels_visible"]["detail"]


def test_vec_suggested_action_visible_v1(_result):
    assert _c(_result)["suggested_action_visible"]["ok"], _c(_result)["suggested_action_visible"]["detail"]


def test_vec_build_surface_visible_v1(_result):
    assert _c(_result)["build_surface_visible"]["ok"], _c(_result)["build_surface_visible"]["detail"]


def test_vec_research_surface_visible_v1(_result):
    assert _c(_result)["research_surface_visible"]["ok"], _c(_result)["research_surface_visible"]["detail"]


def test_vec_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
