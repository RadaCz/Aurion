from __future__ import annotations

from pathlib import Path

from tools.progression_30min_autoplayer_v1 import classify_progression_verdict, percent, run_progression_30min


def test_progression_30min_autoplayer_passes_and_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_progression_30min(workdir=tmp_path / "wd", report_dir=tmp_path / "reports")

    assert doc["schema"] == "progression_30min_autoplayer_v1"
    assert doc["ok"] is True
    assert doc["verdict"] == "PROGRESSION_30MIN_PLAYABLE"
    assert doc["progression_score"] >= 90
    assert doc["economy_score"] >= 80
    assert doc["decision_score"] >= 90
    assert doc["copy_score"] >= 90
    assert doc["proof_score"] >= 90
    assert doc["failed_steps"] == []
    assert doc["economy_flags"]["resource_delta_after_ticks"] is True
    assert doc["economy_flags"]["build_completion_seen"] is True
    assert doc["copy_flags"]["raw_command_tokens_absent"] is True
    assert "Storage" in doc["command_feedback"]["after_second_build"]["summary"]
    assert (tmp_path / "reports" / "progression_30min_report.json").exists()
    assert (tmp_path / "reports" / "progression_30min_report.md").exists()
    assert (tmp_path / "reports" / "progression_30min_report.html").exists()


def test_progression_30min_verdict_uses_full_state_v1() -> None:
    assert classify_progression_verdict(100, 100, 100, 100, 100, []) == "PROGRESSION_30MIN_PLAYABLE"
    assert classify_progression_verdict(100, 100, 100, 100, 100, ["failed_step"]) == "PROGRESSION_30MIN_NEEDS_UX_FIX"
    assert classify_progression_verdict(100, 50, 100, 100, 100, []) == "PROGRESSION_30MIN_NEEDS_UX_FIX"
    assert classify_progression_verdict(60, 100, 100, 100, 100, []) == "PROGRESSION_30MIN_NOT_PLAYABLE"


def test_progression_percent_logic_v1() -> None:
    assert percent({"a": True, "b": True}) == 100
    assert percent({"a": True, "b": False}) == 50
    assert percent({}) == 0
