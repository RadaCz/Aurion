"""Patch 647 — PvP Basic Contract tests."""
from __future__ import annotations
import pytest
from tools.pvp_basic_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("pvp_647")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_pvp_player_a_bootstrap(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["player_a_bootstrap"]["ok"], chk["player_a_bootstrap"]["detail"]


def test_pvp_player_b_bootstrap(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["player_b_bootstrap"]["ok"], chk["player_b_bootstrap"]["detail"]


def test_pvp_war_declare_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["war_declare_command_wired"]["ok"], chk["war_declare_command_wired"]["detail"]


def test_pvp_war_declare_response_structured(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["war_declare_response_structured"]["ok"], chk["war_declare_response_structured"]["detail"]


def test_pvp_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_player_a_has_human_fields"]["ok"], chk["lar_player_a_has_human_fields"]["detail"]


def test_pvp_tick_runs(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tick_runs_after_pvp_declare"]["ok"], chk["tick_runs_after_pvp_declare"]["detail"]


def test_pvp_capture_tile_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["capture_tile_command_wired"]["ok"], chk["capture_tile_command_wired"]["detail"]
