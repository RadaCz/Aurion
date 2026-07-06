from __future__ import annotations

from pathlib import Path

from tools.second_loop_autoplayer_v1 import classify_score, classify_second_loop_verdict, decision_score, run_second_loop


def test_second_loop_autoplayer_passes_and_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_second_loop(workdir=tmp_path / "wd", report_dir=tmp_path / "reports")

    assert doc["schema"] == "second_loop_autoplayer_v1"
    assert doc["ok"] is True
    assert doc["verdict"] == "SECOND_LOOP_PLAYABLE"
    assert doc["second_loop_score"] >= 90
    assert doc["decision_score"] >= 90
    assert doc["failed_steps"] == []
    assert doc["decision_flags"]["has_followup_choice"] is True
    assert doc["decision_flags"]["has_map_option"] is True
    assert doc["decision_flags"]["has_resource_pressure"] is True
    assert "Storage" in doc["command_feedback"]["after_second_build"]["summary"]
    assert "Farm" not in doc["command_feedback"]["after_second_build"]["summary"]
    assert (tmp_path / "reports" / "second_loop_report.json").exists()
    assert (tmp_path / "reports" / "second_loop_report.md").exists()
    assert (tmp_path / "reports" / "second_loop_report.html").exists()


def test_second_loop_decision_score_logic_v1() -> None:
    assert decision_score({"a": True, "b": True}) == 100
    assert decision_score({"a": True, "b": False}) == 50
    assert decision_score({}) == 0


def test_second_loop_verdict_logic_v1() -> None:
    assert classify_score(100) == "SECOND_LOOP_PLAYABLE"
    assert classify_score(75) == "SECOND_LOOP_NEEDS_UX_FIX"
    assert classify_score(60) == "SECOND_LOOP_NOT_PLAYABLE_YET"
    assert classify_second_loop_verdict(100, 100, []) == "SECOND_LOOP_PLAYABLE"
    assert classify_second_loop_verdict(100, 50, []) == "SECOND_LOOP_NEEDS_UX_FIX"
    assert classify_second_loop_verdict(100, 100, ["failed_step"]) == "SECOND_LOOP_NEEDS_UX_FIX"
    assert classify_second_loop_verdict(60, 100, []) == "SECOND_LOOP_NOT_PLAYABLE_YET"
