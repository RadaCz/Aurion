from __future__ import annotations

import json
from pathlib import Path

from tools.one_more_click_bot_v1 import classify_one_more_click, run_one_more_click


def test_one_more_click_bot_passes_current_progression_ui_v1(tmp_path: Path) -> None:
    doc = run_one_more_click(workdir=tmp_path / "work", report_dir=tmp_path / "reports")

    assert doc["schema"] == "one_more_click_bot_v1"
    assert doc["verdict"] == "ONE_MORE_CLICK_READY"
    assert doc["one_more_click_score"] == 100
    assert doc["failed_steps"] == []
    assert doc["ready_for_human_playtest"] is True


def test_one_more_click_bot_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_one_more_click(workdir=tmp_path / "work", report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "one_more_click_report.json"
    md_path = tmp_path / "reports" / "one_more_click_report.md"
    html_path = tmp_path / "reports" / "one_more_click_report.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Aurion One More Click Bot" in md_path.read_text(encoding="utf-8")
    assert "Aurion One More Click Bot" in html_path.read_text(encoding="utf-8")


def test_one_more_click_bot_required_after_action_surfaces_v1(tmp_path: Path) -> None:
    doc = run_one_more_click(workdir=tmp_path / "work", report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "progression_base_playable",
        "first_build_result_visible",
        "first_build_next_click_visible",
        "travel_result_visible",
        "travel_next_click_visible",
        "second_build_result_visible",
        "second_build_next_click_visible",
        "ui_next_step_surface_visible",
        "ui_reward_surface_visible",
        "report_proof_path_visible",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_one_more_click_bot_classification_is_fail_closed_v1() -> None:
    assert classify_one_more_click(100, []) == "ONE_MORE_CLICK_READY"
    assert classify_one_more_click(80, ["travel_next_click_visible"]) == "ONE_MORE_CLICK_WEAK"
    assert classify_one_more_click(80, ["first_build_next_click_visible"]) == "ONE_MORE_CLICK_BLOCKED"
    assert classify_one_more_click(60, []) == "ONE_MORE_CLICK_BLOCKED"


def test_one_more_click_bot_does_not_claim_fun_truth_v1(tmp_path: Path) -> None:
    doc = run_one_more_click(workdir=tmp_path / "work", report_dir=tmp_path / "reports")
    guardrails = "\n".join(doc["guardrails"]).lower()

    assert "cannot prove fun" in guardrails
    assert doc["determinism"]["wall_clock_used_for_truth"] is False
    assert doc["determinism"]["random"] is False
    assert doc["determinism"]["direct_core_state_mutation"] is False
