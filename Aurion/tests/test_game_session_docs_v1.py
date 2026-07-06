"""Patches 724 + 729 — First Session Script and Manual Tester Scenario docs."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_FIRST = ROOT / "reports" / "FIRST_SESSION_SCRIPT_724.md"
_SCENARIO = ROOT / "reports" / "GAME_MANUAL_TESTER_SCENARIO_729.md"


def test_first_session_script_exists_v1():
    assert _FIRST.exists()


def test_first_session_script_covers_15_min_v1():
    text = _FIRST.read_text(encoding="utf-8").lower()
    for kw in ("village", "map", "research", "report", "export proof"):
        assert kw in text, f"first session script missing {kw!r}"


def test_first_session_script_lists_success_criteria_v1():
    text = _FIRST.read_text(encoding="utf-8").lower()
    assert "success criteria" in text


def test_manual_tester_scenario_exists_v1():
    assert _SCENARIO.exists()


def test_manual_tester_scenario_has_steps_v1():
    text = _SCENARIO.read_text(encoding="utf-8").lower()
    assert "beta start" in text
    assert "last action report" in text


def test_manual_tester_scenario_warns_known_limitations_v1():
    text = _SCENARIO.read_text(encoding="utf-8")
    assert "KNOWN_LIMITATIONS_ALPHA.md" in text


def test_manual_tester_scenario_points_to_feedback_v1():
    text = _SCENARIO.read_text(encoding="utf-8")
    assert "alpha_feedback" in text
