"""Patch 716 — Gear Squad Training contract tests."""
from __future__ import annotations
import pytest
from tools.gear_squad_training_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("gs_716")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_gs_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_gs_village_surface_readable_v1(_result):
    assert _c(_result)["village_surface_readable"]["ok"]


def test_gs_equip_villagers_wired_v1(_result):
    assert _c(_result)["equip_villagers_wired"]["ok"], _c(_result)["equip_villagers_wired"]["detail"]


def test_gs_lar_has_human_fields_v1(_result):
    assert _c(_result)["lar_has_human_fields"]["ok"], _c(_result)["lar_has_human_fields"]["detail"]


def test_gs_gear_transform_wired_v1(_result):
    assert _c(_result)["gear_transform_wired"]["ok"], _c(_result)["gear_transform_wired"]["detail"]


def test_gs_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
