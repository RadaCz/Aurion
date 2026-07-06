"""Patch 648 — Mafia Basic Contract tests."""
from __future__ import annotations
import pytest
from tools.mafia_basic_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("mafia_648")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_mafia_endpoint_exists(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["mafia_endpoint_exists"]["ok"], chk["mafia_endpoint_exists"]["detail"]


def test_mafia_bootstrap_ok(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["bootstrap_ok"]["ok"], chk["bootstrap_ok"]["detail"]


def test_mafia_endpoint_after_bootstrap(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["mafia_endpoint_after_bootstrap"]["ok"], chk["mafia_endpoint_after_bootstrap"]["detail"]


def test_mafia_extort_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["mafia_extort_command_wired"]["ok"], chk["mafia_extort_command_wired"]["detail"]


def test_mafia_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields"]["ok"], chk["lar_has_human_fields"]["detail"]


def test_mafia_sabotage_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["mafia_sabotage_command_wired"]["ok"], chk["mafia_sabotage_command_wired"]["detail"]


def test_mafia_tick_runs(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tick_runs_after_mafia"]["ok"], chk["tick_runs_after_mafia"]["detail"]


def test_mafia_endpoint_after_tick(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["mafia_endpoint_ok_after_tick"]["ok"], chk["mafia_endpoint_ok_after_tick"]["detail"]
