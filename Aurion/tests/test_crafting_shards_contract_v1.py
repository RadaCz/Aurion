"""Patch 643 — Crafting Shards Contract tests."""
from __future__ import annotations
import pytest
from tools.crafting_shards_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("craft_643")
    rp = wd / "report.json"
    return run_contract(workdir=wd / "game", report_path=rp)


def test_crafting_alchemy_importable(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["alchemy_catalog_importable"]["ok"], chk["alchemy_catalog_importable"]["detail"]


def test_crafting_no_bare_random(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["no_bare_random_in_tick_runner"]["ok"], chk["no_bare_random_in_tick_runner"]["detail"]


def test_crafting_bootstrap_ok(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["bootstrap_ok"]["ok"], chk["bootstrap_ok"]["detail"]


def test_crafting_tile_explain_responds(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tile_explain_responds"]["ok"], chk["tile_explain_responds"]["detail"]


def test_crafting_alchemy_combine_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["alchemy_combine_command_wired"]["ok"], chk["alchemy_combine_command_wired"]["detail"]


def test_crafting_lar_has_human_fields(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["lar_has_human_fields"]["ok"], chk["lar_has_human_fields"]["detail"]


def test_crafting_salvage_item_wired(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["salvage_item_command_wired"]["ok"], chk["salvage_item_command_wired"]["detail"]


def test_crafting_tick_runs(_result):
    chk = {c["name"]: c for c in _result["checks"]}
    assert chk["tick_runs_after_crafting"]["ok"], chk["tick_runs_after_crafting"]["detail"]
