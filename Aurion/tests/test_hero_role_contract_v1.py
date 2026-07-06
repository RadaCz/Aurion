"""Patch 715 — Hero Command Role contract tests."""
from __future__ import annotations
import pytest
from tools.hero_role_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("hr_715")
    return run_contract(workdir=wd / "game", report_path=wd / "r.json")


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_hr_bootstrap_ok_v1(_result):
    assert _c(_result)["bootstrap_ok"]["ok"]


def test_hr_create_wired_v1(_result):
    assert _c(_result)["hero_create_wired"]["ok"], _c(_result)["hero_create_wired"]["detail"]


def test_hr_lar_has_human_fields_v1(_result):
    assert _c(_result)["lar_has_human_fields"]["ok"], _c(_result)["lar_has_human_fields"]["detail"]


def test_hr_profile_readable_v1(_result):
    assert _c(_result)["profile_readable_after_hero"]["ok"], _c(_result)["profile_readable_after_hero"]["detail"]


def test_hr_tile_explain_stable_v1(_result):
    assert _c(_result)["tile_explain_stable_after_hero"]["ok"], _c(_result)["tile_explain_stable_after_hero"]["detail"]


def test_hr_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
