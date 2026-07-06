from __future__ import annotations

import json
from pathlib import Path

from tools.ui_stage_shell_gate_v1 import classify_stage_shell, run_ui_stage_shell_gate


def test_ui_stage_shell_gate_passes_current_ui_v1(tmp_path: Path) -> None:
    doc = run_ui_stage_shell_gate(report_dir=tmp_path / "reports")

    assert doc["schema"] == "ui_stage_shell_gate_v1"
    assert doc["verdict"] == "PLAYER_STAGE_SHELL_READY"
    assert doc["stage_shell_score"] == 100
    assert doc["failed_steps"] == []


def test_ui_stage_shell_gate_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_ui_stage_shell_gate(report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "ui_stage_shell_gate_v1.json"
    md_path = tmp_path / "reports" / "ui_stage_shell_gate_v1.md"
    html_path = tmp_path / "reports" / "ui_stage_shell_gate_v1.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Aurion UI Stage Shell" in md_path.read_text(encoding="utf-8")
    assert "Aurion UI Stage Shell" in html_path.read_text(encoding="utf-8")


def test_ui_stage_shell_gate_required_steps_v1(tmp_path: Path) -> None:
    doc = run_ui_stage_shell_gate(report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "stage_shell_file_exists",
        "stage_shell_script_loaded",
        "loaded_after_existing_ui_modules",
        "five_primary_panes_defined",
        "tabs_bound_to_panes",
        "stage_header_injected",
        "one_scene_css_contract",
        "debug_surfaces_hidden",
        "start_card_hides_after_session",
        "more_keeps_advanced_systems",
        "ui_only_no_network_or_mutation",
        "player_copy_guidance_present",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_ui_stage_shell_gate_classification_is_fail_closed_v1() -> None:
    assert classify_stage_shell(100, []) == "PLAYER_STAGE_SHELL_READY"
    assert classify_stage_shell(88, ["debug_surfaces_hidden"]) == "PLAYER_STAGE_SHELL_NEEDS_P1_POLISH"
    assert classify_stage_shell(88, ["one_scene_css_contract"]) == "PLAYER_STAGE_SHELL_BLOCKED"
    assert classify_stage_shell(70, []) == "PLAYER_STAGE_SHELL_BLOCKED"


def test_ui_stage_shell_gate_does_not_claim_fun_truth_v1(tmp_path: Path) -> None:
    doc = run_ui_stage_shell_gate(report_dir=tmp_path / "reports")
    guardrails = "\n".join(doc["guardrails"]).lower()

    assert "cannot prove fun" in guardrails
    assert doc["determinism"]["network"] == "none"
    assert doc["determinism"]["direct_core_state_mutation"] is False
