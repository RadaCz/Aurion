"""Patch 725 — Game UX Copy contract tests."""
from __future__ import annotations
import pytest
from tools.game_ux_copy_contract_v1 import run_contract


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("ux_725") / "r.json"
    return run_contract(report_path=rp)


def _c(r):
    return {c["name"]: c for c in r["checks"]}


def test_ux_game_web_ui_exists_v1(_result):
    assert _c(_result)["game_web_ui_exists"]["ok"]


def test_ux_game_web_ui_no_debug_tokens_v1(_result):
    assert _c(_result)["game_web_ui_no_rendered_debug_tokens"]["ok"], _c(_result)["game_web_ui_no_rendered_debug_tokens"]["detail"]


def test_ux_telegram_no_debug_tokens_v1(_result):
    assert _c(_result)["telegram_mini_app_no_rendered_debug_tokens"]["ok"], _c(_result)["telegram_mini_app_no_rendered_debug_tokens"]["detail"]


def test_ux_game_web_ui_has_labels_v1(_result):
    assert _c(_result)["game_web_ui_has_human_labels"]["ok"]


def test_ux_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_checks']}"
