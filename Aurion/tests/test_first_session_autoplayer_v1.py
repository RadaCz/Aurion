from __future__ import annotations

import json
from pathlib import Path

from tools.first_session_autoplayer_v1 import classify_score, run_autoplayer


def test_first_session_autoplayer_passes_with_playable_score_v1(tmp_path: Path) -> None:
    doc = run_autoplayer(workdir=tmp_path / "wd", report_dir=tmp_path / "reports")

    assert doc["schema"] == "first_session_autoplayer_v1"
    assert doc["verdict"] == "FIRST_SESSION_PLAYABLE"
    assert doc["ok"] is True
    assert doc["first_session_score"] >= 90
    assert doc["failed_steps"] == []
    assert (tmp_path / "reports" / "first_session_report.json").exists()
    assert (tmp_path / "reports" / "first_session_report.md").exists()
    assert (tmp_path / "reports" / "first_session_report.html").exists()


def test_first_session_autoplayer_report_has_no_silent_fail_steps_v1(tmp_path: Path) -> None:
    doc = run_autoplayer(workdir=tmp_path / "wd", report_dir=tmp_path / "reports")
    raw = json.loads((tmp_path / "reports" / "first_session_report.json").read_text(encoding="utf-8"))

    steps = raw["steps"]
    assert len(steps) == 10
    for step in steps:
        assert isinstance(step["name"], str) and step["name"]
        assert isinstance(step["ok"], bool)
        assert isinstance(step["detail"], str) and step["detail"], step["name"]
        assert step["points"] in (0, 10)
        assert isinstance(step["evidence"], dict)

    feedback = doc["command_feedback"]
    assert feedback["after_build"]["summary"]
    assert feedback["after_build"]["next_hint"]
    assert feedback["after_map_action"]["summary"]
    assert feedback["after_map_action"]["next_hint"]


def test_first_session_score_classification_v1() -> None:
    assert classify_score(100) == "FIRST_SESSION_PLAYABLE"
    assert classify_score(90) == "FIRST_SESSION_PLAYABLE"
    assert classify_score(89) == "FIRST_SESSION_NEEDS_UX_FIX"
    assert classify_score(70) == "FIRST_SESSION_NEEDS_UX_FIX"
    assert classify_score(69) == "NOT_PLAYABLE_YET"


def test_web_ui_knows_what_to_do_next_contract_v1() -> None:
    root = Path(__file__).resolve().parents[1]
    index = (root / "clients" / "game_api" / "web_ui" / "index.html").read_text(encoding="utf-8")
    ui_map = (root / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js").read_text(encoding="utf-8")
    ui_reports = (root / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js").read_text(encoding="utf-8")
    ui_errors = (root / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_errors.js").read_text(encoding="utf-8")
    tabs = (root / "clients" / "game_api" / "web_ui" / "ui" / "ui_tabs_impl.js").read_text(encoding="utf-8")

    assert 'id="nextStepPanel"' in index
    assert 'data-tab="map"' in index or 'Map' in index
    assert 'data-tab="village"' in index or 'Village' in index
    assert 'data-tab="reports"' in index or 'Reports' in index
    assert "Build your first Farm" in ui_map
    assert "Scan to reveal targets" in ui_map
    assert "disable with reasons" in ui_map
    assert "reason_text" in ui_errors
    assert "Action rejected" in ui_errors
    assert "what next" in ui_reports.lower()
    assert "reports" in tabs.lower()


def test_first_session_autoplayer_html_evidence_and_no_regression_on_pass_v1(tmp_path: Path) -> None:
    doc = run_autoplayer(workdir=tmp_path / "wd", report_dir=tmp_path / "reports")

    html_report = (tmp_path / "reports" / "first_session_report.html").read_text(encoding="utf-8")
    assert "Aurion First Session Evidence" in html_report
    assert "Player meaning" in html_report
    assert "FIRST_SESSION_PLAYABLE" in html_report
    assert isinstance(doc["copy_warnings"], list)
    assert not (tmp_path / "regressions" / "first_session_regression_latest.md").exists()


def test_first_session_autoplayer_steps_include_player_meaning_v1(tmp_path: Path) -> None:
    doc = run_autoplayer(workdir=tmp_path / "wd", report_dir=tmp_path / "reports")

    for step in doc["steps"]:
        assert isinstance(step["player_meaning"], str) and step["player_meaning"]
