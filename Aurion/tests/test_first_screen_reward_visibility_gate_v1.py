from __future__ import annotations

import json
from pathlib import Path

from tools.first_screen_reward_visibility_gate_v1 import classify_first_screen, run_first_screen_reward_gate


def test_first_screen_reward_gate_passes_current_ui_v1(tmp_path: Path) -> None:
    doc = run_first_screen_reward_gate(report_dir=tmp_path / "reports")

    assert doc["schema"] == "first_screen_reward_visibility_gate_v1"
    assert doc["verdict"] == "FIRST_SCREEN_REWARD_VISIBILITY_PASS"
    assert doc["first_screen_reward_score"] == 100
    assert doc["failed_steps"] == []


def test_first_screen_reward_gate_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_first_screen_reward_gate(report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "first_screen_reward_visibility_gate_v1.json"
    md_path = tmp_path / "reports" / "first_screen_reward_visibility_gate_v1.md"
    html_path = tmp_path / "reports" / "first_screen_reward_visibility_gate_v1.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Aurion First Screen" in md_path.read_text(encoding="utf-8")
    assert "Aurion First Screen" in html_path.read_text(encoding="utf-8")


def test_first_screen_reward_gate_required_surfaces_v1(tmp_path: Path) -> None:
    doc = run_first_screen_reward_gate(report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "single_primary_start_cta",
        "cta_before_developer_tools",
        "first_ten_minutes_plan",
        "reward_panel_dom",
        "reward_helper_defined",
        "reward_hook_called_after_start",
        "next_step_panel_dom",
        "last_action_report_panel_dom",
        "export_proof_panel_dom",
        "proof_strip_reward_path",
        "reports_next_hint_rendering",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_first_screen_reward_gate_classification_is_fail_closed_v1() -> None:
    assert classify_first_screen(100, []) == "FIRST_SCREEN_REWARD_VISIBILITY_PASS"
    assert classify_first_screen(80, ["reward_panel_dom"], canonical_play=False) == "FIRST_SCREEN_REWARD_VISIBILITY_NEEDS_P1_POLISH"
    assert classify_first_screen(80, ["single_primary_start_cta"], canonical_play=False) == "FIRST_SCREEN_REWARD_VISIBILITY_BLOCKED"
    assert classify_first_screen(60, [], canonical_play=False) == "FIRST_SCREEN_REWARD_VISIBILITY_BLOCKED"


def test_first_screen_reward_gate_does_not_claim_fun_truth_v1(tmp_path: Path) -> None:
    doc = run_first_screen_reward_gate(report_dir=tmp_path / "reports")
    guardrails = "\n".join(doc["guardrails"]).lower()

    assert "cannot prove fun" in guardrails
    assert doc["determinism"]["network"] == "none"
    assert doc["determinism"]["direct_core_state_mutation"] is False
