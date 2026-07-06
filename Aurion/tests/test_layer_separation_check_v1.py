"""Patch 686 — Layer Separation Check tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.layer_separation_check_v1 import run_check


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("layer_685") / "report.json"
    return run_check(report_path=rp)


def test_layer_sep_schema_correct_v1(_result):
    assert _result.get("schema") == "layer_separation_check_v1"


def test_layer_sep_game_no_studio_import_v1(_result):
    r = {x["rule"]: x for x in _result["results"]}
    assert r["game_no_studio_import"]["ok"], r["game_no_studio_import"]["violations"]


def test_layer_sep_game_no_clients_import_v1(_result):
    r = {x["rule"]: x for x in _result["results"]}
    assert r["game_no_clients_import"]["ok"], r["game_no_clients_import"]["violations"]


def test_layer_sep_studio_no_game_mvp_import_v1(_result):
    r = {x["rule"]: x for x in _result["results"]}
    assert r["studio_no_game_mvp_import"]["ok"], r["studio_no_game_mvp_import"]["violations"]


def test_layer_sep_core_no_game_import_v1(_result):
    r = {x["rule"]: x for x in _result["results"]}
    assert r["core_no_game_import"]["ok"], r["core_no_game_import"]["violations"]


def test_layer_sep_core_no_studio_import_v1(_result):
    r = {x["rule"]: x for x in _result["results"]}
    assert r["core_no_studio_import"]["ok"], r["core_no_studio_import"]["violations"]


def test_layer_sep_all_rules_pass_v1(_result):
    assert _result["ok"], f"failed rules: {_result['failed_rules']}"
