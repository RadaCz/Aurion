"""Patch 730 — Game Alpha Depth Gate tests."""
from __future__ import annotations
import pytest
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists
from tools.game_alpha_depth_gate_v1 import run_gate


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("gad_730")
    return run_gate(workdir=wd / "runs", report_path=wd / "gate.json")


def _s(r):
    return {x["slug"]: x for x in r["steps"]}


def test_gad_game_loop_gate_v1(_result):
    assert _s(_result)["720_game_loop_gate"]["ok"], _s(_result)["720_game_loop_gate"]["detail"]


def test_gad_map_expansion_v1(_result):
    assert _s(_result)["721_map_expansion"]["ok"], _s(_result)["721_map_expansion"]["detail"]


def test_gad_tutorial_hints_v1(_result):
    assert _s(_result)["723_tutorial_hints"]["ok"], _s(_result)["723_tutorial_hints"]["detail"]


def test_gad_game_ux_copy_v1(_result):
    assert _s(_result)["725_game_ux_copy"]["ok"], _s(_result)["725_game_ux_copy"]["detail"]


def test_gad_game_balance_v1(_result):
    assert _s(_result)["726_game_balance"]["ok"], _s(_result)["726_game_balance"]["detail"]


def test_gad_save_load_v1(_result):
    assert _s(_result)["727_save_load"]["ok"], _s(_result)["727_save_load"]["detail"]


def test_gad_export_proof_v2_v1(_result):
    assert _s(_result)["728_export_proof_v2"]["ok"], _s(_result)["728_export_proof_v2"]["detail"]


def test_gad_report_journal_present_v1(_result):
    assert _s(_result)["722_report_journal_tool"]["ok"]


def test_gad_session_docs_present_v1(_result):
    assert _s(_result)["724_first_session_script"]["ok"]
    assert _s(_result)["729_manual_tester_scenario"]["ok"]


def test_gad_verdict_pass_v1(_result):
    assert _result["verdict"] == "GAME_ALPHA_DEPTH_PASS", f"failed={_result['failed_slugs']}"


def test_gad_cmd_launcher_exists_v1():
    assert root_cmd_exists("RUN_GAME_ALPHA_DEPTH_GATE.cmd")
    assert "game_alpha_depth_gate_v1.py" in read_root_cmd("RUN_GAME_ALPHA_DEPTH_GATE.cmd")
