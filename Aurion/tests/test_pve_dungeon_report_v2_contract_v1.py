"""Patch 717 — PvE Dungeon Report v2 contract tests."""
from __future__ import annotations
import pytest
from tools.pve_dungeon_report_v2_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("dr_717")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_dr_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_dr_expedition_surface_present_v1(_result):
    assert _c(_result)["expedition_surface_present"]["ok"], _c(_result)["expedition_surface_present"]["detail"]


def test_dr_expedition_start_wired_v1(_result):
    assert _c(_result)["expedition_start_wired"]["ok"], _c(_result)["expedition_start_wired"]["detail"]


def test_dr_report_human_readable_v1(_result):
    assert _c(_result)["dungeon_report_human_readable"]["ok"], _c(_result)["dungeon_report_human_readable"]["detail"]


def test_dr_report_summary_nonempty_v1(_result):
    assert _c(_result)["dungeon_report_summary_nonempty"]["ok"], _c(_result)["dungeon_report_summary_nonempty"]["detail"]


def test_dr_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
