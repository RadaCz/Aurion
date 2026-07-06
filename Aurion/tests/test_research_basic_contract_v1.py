"""Patch 642 — Research Basic Contract tests."""
from __future__ import annotations
import pytest
from tools.research_basic_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("res_642")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_research_bootstrap_ok(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["bootstrap_ok"]["ok"], chk["bootstrap_ok"]["detail"]


def test_research_tile_explain_has_section(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_has_research_section"]["ok"], chk["tile_explain_has_research_section"]["detail"]


def test_research_start_command_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["research_start_command_wired"]["ok"], chk["research_start_command_wired"]["detail"]


def test_research_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields"]["ok"], chk["lar_has_human_fields"]["detail"]


def test_research_tick_runs(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tick_runs_after_research"]["ok"], chk["tick_runs_after_research"]["detail"]


def test_research_tile_explain_after_tick(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_ok_after_tick"]["ok"], chk["tile_explain_ok_after_tick"]["detail"]
