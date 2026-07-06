"""Patch 727 — Game Save/Load Integrity contract tests."""
from __future__ import annotations
import pytest
from tools.save_load_integrity_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("sl_727")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_sl_session_a_bootstrap_v1(_result):
    assert _c(_result)["session_a_bootstrap"]["ok"], _c(_result)["session_a_bootstrap"]["detail"]


def test_sl_session_a_profile_readable_v1(_result):
    assert _c(_result)["session_a_profile_readable"]["ok"], _c(_result)["session_a_profile_readable"]["detail"]


def test_sl_profile_persists_after_restart_v1(_result):
    assert _c(_result)["profile_persists_after_restart"]["ok"], _c(_result)["profile_persists_after_restart"]["detail"]


def test_sl_village_state_readable_after_restart_v1(_result):
    assert _c(_result)["village_state_readable_after_restart"]["ok"], _c(_result)["village_state_readable_after_restart"]["detail"]


def test_sl_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
