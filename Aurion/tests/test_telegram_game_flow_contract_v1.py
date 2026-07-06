"""Patches 761/762/764/766 — Telegram Game Flow contract tests."""
from __future__ import annotations
import pytest
from tools.telegram_game_flow_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("tgf_762") / "r.json"
    return run_contract(report_path=rp)


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_tgf_index_exists_v1(_result):
    assert _c(_result)["telegram_index_exists"]["ok"]


def test_tgf_has_village_v1(_result):
    assert _c(_result)["index_has_village"]["ok"]


def test_tgf_has_map_v1(_result):
    assert _c(_result)["index_has_map"]["ok"]


def test_tgf_has_last_action_report_v1(_result):
    assert _c(_result)["index_has_lastActionReport"]["ok"]


def test_tgf_has_export_proof_v1(_result):
    assert _c(_result)["index_has_exportProof"]["ok"]


def test_tgf_links_portal_studio_v1(_result):
    assert _c(_result)["index_links_portal_and_studio"]["ok"]


def test_tgf_reports_js_lar_v1(_result):
    assert _c(_result)["reports_js_loadLastActionReport"]["ok"]


def test_tgf_reports_js_export_v1(_result):
    assert _c(_result)["reports_js_loadExportProof"]["ok"]


def test_tgf_errors_readable_v1(_result):
    assert _c(_result)["errors_js_has_readable_states"]["ok"], _c(_result)["errors_js_has_readable_states"]["detail"]


def test_tgf_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
