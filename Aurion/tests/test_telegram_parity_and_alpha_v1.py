"""Patches 768/769/770 — Telegram Parity Matrix + Alpha Gate tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists
from tools.telegram_parity_matrix_v1 import run_matrix
from tools.telegram_alpha_gate_v1 import run_gate

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def _matrix(tmp_path_factory):
    rp = tmp_path_factory.mktemp("tgp_769") / "m.json"
    return run_matrix(report_path=rp)


@pytest.fixture(scope="module")
def _gate(tmp_path_factory):
    wd = tmp_path_factory.mktemp("tga_770")
    return run_gate(workdir=wd / "runs", report_path=wd / "gate.json")


def test_parity_all_features_v1(_matrix):
    assert _matrix["verdict"] == "TELEGRAM_PARITY_PASS", f"gaps={_matrix['gaps']}"


def test_parity_covers_core_features_v1(_matrix):
    feats = {r["feature"] for r in _matrix["rows"]}
    for f in ("profile", "village", "map", "last_action_report", "export_proof"):
        assert f in feats


def test_alpha_game_flow_v1(_gate):
    s = {x["name"]: x for x in _gate["steps"]}
    assert s["telegram_game_flow_762"]["ok"], s["telegram_game_flow_762"]["detail"]


def test_alpha_parity_v1(_gate):
    s = {x["name"]: x for x in _gate["steps"]}
    assert s["telegram_parity_769"]["ok"], s["telegram_parity_769"]["detail"]


def test_alpha_ui_text_v1(_gate):
    s = {x["name"]: x for x in _gate["steps"]}
    assert s["telegram_ui_text_765"]["ok"], s["telegram_ui_text_765"]["detail"]


def test_alpha_manual_scenario_present_v1(_gate):
    s = {x["name"]: x for x in _gate["steps"]}
    assert s["manual_scenario_768"]["ok"]


def test_alpha_verdict_pass_v1(_gate):
    assert _gate["verdict"] == "TELEGRAM_ALPHA_PASS", f"failed={_gate['failed_steps']}"


def test_alpha_cmd_launcher_exists_v1():
    assert root_cmd_exists("RUN_TELEGRAM_ALPHA_GATE.cmd")
    assert "telegram_alpha_gate_v1.py" in read_root_cmd("RUN_TELEGRAM_ALPHA_GATE.cmd")


def test_manual_scenario_doc_exists_v1():
    doc = ROOT / "reports" / "TELEGRAM_MANUAL_TESTER_SCENARIO_768.md"
    assert doc.exists()
    assert "area" in doc.read_text(encoding="utf-8").lower()
