"""Patch 649 — DAO Basic Contract tests."""
from __future__ import annotations
import pytest
from tools.dao_basic_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("dao_649")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_dao_bootstrap_ok(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["bootstrap_ok"]["ok"], chk["bootstrap_ok"]["detail"]


def test_dao_propose_command_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["dao_propose_command_wired"]["ok"], chk["dao_propose_command_wired"]["detail"]


def test_dao_propose_returns_id(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["dao_propose_returns_id"]["ok"], chk["dao_propose_returns_id"]["detail"]


def test_dao_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields"]["ok"], chk["lar_has_human_fields"]["detail"]


def test_dao_vote_command_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["dao_vote_command_wired"]["ok"], chk["dao_vote_command_wired"]["detail"]


def test_dao_tick_runs(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tick_runs_after_dao_vote"]["ok"], chk["tick_runs_after_dao_vote"]["detail"]


def test_dao_tile_explain_after_governance(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_ok_after_governance_tick"]["ok"], chk["tile_explain_ok_after_governance_tick"]["detail"]


def test_dao_lar_after_vote(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields_after_vote"]["ok"], chk["lar_has_human_fields_after_vote"]["detail"]
