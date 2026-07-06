"""Patch 645 — Gear Squad Contract tests."""
from __future__ import annotations
import pytest
from tools.gear_squad_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("gear_645")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_gear_bootstrap_ok(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["bootstrap_ok"]["ok"], chk["bootstrap_ok"]["detail"]


def test_gear_tile_explain_troops_context(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_shows_troops_context"]["ok"], chk["tile_explain_shows_troops_context"]["detail"]


def test_gear_equip_villagers_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["equip_villagers_command_wired"]["ok"], chk["equip_villagers_command_wired"]["detail"]


def test_gear_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields"]["ok"], chk["lar_has_human_fields"]["detail"]


def test_gear_transform_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["gear_transform_command_wired"]["ok"], chk["gear_transform_command_wired"]["detail"]


def test_gear_tick_runs(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tick_runs_after_equip"]["ok"], chk["tick_runs_after_equip"]["detail"]
