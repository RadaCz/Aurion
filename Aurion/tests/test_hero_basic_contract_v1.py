"""Patch 644 — Hero Basic Contract tests."""
from __future__ import annotations
import pytest
from tools.hero_basic_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("hero_644")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_hero_bootstrap_ok(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["bootstrap_ok"]["ok"], chk["bootstrap_ok"]["detail"]


def test_hero_create_command_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["hero_create_command_wired"]["ok"], chk["hero_create_command_wired"]["detail"]


def test_hero_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields"]["ok"], chk["lar_has_human_fields"]["detail"]


def test_hero_tick_runs(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tick_runs_with_hero_command"]["ok"], chk["tick_runs_with_hero_command"]["detail"]


def test_hero_profile_accessible(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["profile_accessible_after_hero_command"]["ok"], chk["profile_accessible_after_hero_command"]["detail"]


def test_hero_tile_explain_shows_context(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_shows_hero_context"]["ok"], chk["tile_explain_shows_hero_context"]["detail"]
