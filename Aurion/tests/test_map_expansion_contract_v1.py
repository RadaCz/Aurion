"""Patch 721 — Map Expansion contract tests."""
from __future__ import annotations
import pytest
from tools.map_expansion_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("mx_721")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_mx_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_mx_map_returns_tiles_v1(_result):
    assert _c(_result)["map_returns_tiles"]["ok"], _c(_result)["map_returns_tiles"]["detail"]


def test_mx_tile_has_fog_state_v1(_result):
    assert _c(_result)["tile_has_fog_state"]["ok"], _c(_result)["tile_has_fog_state"]["detail"]


def test_mx_tile_offers_travel_v1(_result):
    assert _c(_result)["tile_offers_travel"]["ok"], _c(_result)["tile_offers_travel"]["detail"]


def test_mx_tile_has_claim_or_next_action_v1(_result):
    assert _c(_result)["tile_has_claim_or_next_action"]["ok"], _c(_result)["tile_has_claim_or_next_action"]["detail"]


def test_mx_travel_start_wired_v1(_result):
    assert _c(_result)["travel_start_wired"]["ok"], _c(_result)["travel_start_wired"]["detail"]


def test_mx_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
