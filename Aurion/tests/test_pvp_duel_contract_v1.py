"""Patch 718 — PvP Basic Duel contract tests."""
from __future__ import annotations
import pytest
from tools.pvp_duel_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("pvp_718")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_pvp_player_a_bootstrap_v1(_result):
    assert _c(_result)["player_a_bootstrap"]["ok"], _c(_result)["player_a_bootstrap"]["detail"]


def test_pvp_player_b_bootstrap_v1(_result):
    assert _c(_result)["player_b_bootstrap"]["ok"], _c(_result)["player_b_bootstrap"]["detail"]


def test_pvp_war_declare_wired_v1(_result):
    assert _c(_result)["war_declare_wired"]["ok"], _c(_result)["war_declare_wired"]["detail"]


def test_pvp_war_declare_structured_v1(_result):
    assert _c(_result)["war_declare_structured_response"]["ok"], _c(_result)["war_declare_structured_response"]["detail"]


def test_pvp_lar_human_fields_v1(_result):
    assert _c(_result)["lar_player_a_human_fields"]["ok"], _c(_result)["lar_player_a_human_fields"]["detail"]


def test_pvp_tick_resolves_v1(_result):
    assert _c(_result)["tick_resolves_deterministically"]["ok"]


def test_pvp_state_readable_after_duel_v1(_result):
    assert _c(_result)["state_readable_after_duel"]["ok"], _c(_result)["state_readable_after_duel"]["detail"]


def test_pvp_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
