"""Patch 641 — Village Loop Contract tests."""
from __future__ import annotations
import pytest
from tools.village_loop_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("vl_641")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_village_loop_bootstrap_gives_village_id(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["bootstrap_gives_village_id"]["ok"], chk["bootstrap_gives_village_id"]["detail"]


def test_village_loop_has_resources(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["village_has_resources"]["ok"], chk["village_has_resources"]["detail"]


def test_village_loop_has_buildings(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["village_has_buildings"]["ok"], chk["village_has_buildings"]["detail"]


def test_village_loop_has_suggested_action(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_has_suggested_action"]["ok"], chk["tile_explain_has_suggested_action"]["detail"]


def test_village_loop_upgrade_start_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["village_upgrade_start_wired"]["ok"], chk["village_upgrade_start_wired"]["detail"]


def test_village_loop_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields"]["ok"], chk["lar_has_human_fields"]["detail"]


def test_village_loop_tile_explain_after_tick(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_responds_after_tick"]["ok"], chk["tile_explain_responds_after_tick"]["detail"]
