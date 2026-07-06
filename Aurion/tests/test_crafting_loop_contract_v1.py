"""Patch 714 — Crafting Loop contract tests."""
from __future__ import annotations
import pytest
from tools.crafting_loop_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("cl_714")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_cl_alchemy_catalog_importable_v1(_result):
    assert _c(_result)["alchemy_catalog_importable"]["ok"]


def test_cl_no_unseeded_random_v1(_result):
    assert _c(_result)["no_unseeded_random_in_tick_runner"]["ok"]


def test_cl_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_cl_salvage_wired_v1(_result):
    assert _c(_result)["salvage_wired"]["ok"]


def test_cl_alchemy_combine_wired_v1(_result):
    assert _c(_result)["alchemy_combine_wired"]["ok"]


def test_cl_lar_has_human_fields_v1(_result):
    assert _c(_result)["lar_has_human_fields"]["ok"], _c(_result)["lar_has_human_fields"]["detail"]


def test_cl_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
