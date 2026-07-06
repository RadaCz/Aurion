"""Patch 646 — PvE Dungeon v2 Contract tests."""
from __future__ import annotations
import pytest
from tools.pve_dungeon_v2_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("dg_646")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_dungeon_bootstrap_ok(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["bootstrap_ok"]["ok"], chk["bootstrap_ok"]["detail"]


def test_dungeon_tile_explain_responds(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_responds"]["ok"], chk["tile_explain_responds"]["detail"]


def test_dungeon_expedition_start_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["expedition_start_command_wired"]["ok"], chk["expedition_start_command_wired"]["detail"]


def test_dungeon_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields"]["ok"], chk["lar_has_human_fields"]["detail"]


def test_dungeon_expedition_choose_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["expedition_choose_command_wired"]["ok"], chk["expedition_choose_command_wired"]["detail"]


def test_dungeon_tick_runs(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tick_runs_after_dungeon"]["ok"], chk["tick_runs_after_dungeon"]["detail"]
