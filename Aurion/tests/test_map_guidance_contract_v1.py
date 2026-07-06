"""Patch 719 — Map Guidance contract tests."""
from __future__ import annotations
import pytest
from tools.map_guidance_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("mg_719")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_mg_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_mg_map_loads_v1(_result):
    assert _c(_result)["map_loads"]["ok"], _c(_result)["map_loads"]["detail"]


def test_mg_tile_has_map_guidance_v1(_result):
    assert _c(_result)["tile_has_map_guidance"]["ok"], _c(_result)["tile_has_map_guidance"]["detail"]


def test_mg_guidance_recommends_target_v1(_result):
    assert _c(_result)["guidance_recommends_target"]["ok"], _c(_result)["guidance_recommends_target"]["detail"]


def test_mg_tile_has_next_action_v1(_result):
    assert _c(_result)["tile_has_next_action"]["ok"], _c(_result)["tile_has_next_action"]["detail"]


def test_mg_tile_has_progress_pressure_v1(_result):
    assert _c(_result)["tile_has_progress_pressure"]["ok"], _c(_result)["tile_has_progress_pressure"]["detail"]


def test_mg_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
