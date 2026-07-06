from __future__ import annotations

import json
from pathlib import Path

from tools.ui_scene_director_gate_v1 import classify_scene_director, run_ui_scene_director_gate


def test_ui_scene_director_gate_passes_current_ui_v1(tmp_path: Path) -> None:
    doc = run_ui_scene_director_gate(report_dir=tmp_path / "reports")

    assert doc["schema"] == "ui_scene_director_gate_v1"
    assert doc["verdict"] == "GAME_SCENE_DIRECTOR_READY"
    assert doc["scene_director_score"] == 100
    assert doc["failed_steps"] == []


def test_ui_scene_director_gate_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_ui_scene_director_gate(report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "ui_scene_director_gate_v1.json"
    md_path = tmp_path / "reports" / "ui_scene_director_gate_v1.md"
    html_path = tmp_path / "reports" / "ui_scene_director_gate_v1.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Aurion UI Scene Director" in md_path.read_text(encoding="utf-8")
    assert "Aurion UI Scene Director" in html_path.read_text(encoding="utf-8")


def test_ui_scene_director_gate_required_steps_v1(tmp_path: Path) -> None:
    doc = run_ui_scene_director_gate(report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "director_file_exists",
        "director_loaded_after_stage_shell",
        "five_scene_model_defined",
        "single_scene_layout_function",
        "mutation_observer_present",
        "interval_refresh_present",
        "ui_only_no_network_or_command",
        "scene_dom_contract_present",
        "start_and_dev_surfaces_controlled",
        "more_preserves_advanced_surfaces",
        "public_api_object_present",
        "player_copy_present",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_ui_scene_director_classification_is_fail_closed_v1() -> None:
    assert classify_scene_director(100, []) == "GAME_SCENE_DIRECTOR_READY"
    assert classify_scene_director(88, ["interval_refresh_present"]) == "GAME_SCENE_DIRECTOR_NEEDS_P1_POLISH"
    assert classify_scene_director(88, ["mutation_observer_present"]) == "GAME_SCENE_DIRECTOR_BLOCKED"
    assert classify_scene_director(70, []) == "GAME_SCENE_DIRECTOR_BLOCKED"


def test_ui_scene_director_gate_does_not_claim_fun_truth_v1(tmp_path: Path) -> None:
    doc = run_ui_scene_director_gate(report_dir=tmp_path / "reports")
    guardrails = "\n".join(doc["guardrails"]).lower()

    assert "cannot prove fun" in guardrails
    assert doc["determinism"]["network"] == "none"
    assert doc["determinism"]["direct_core_state_mutation"] is False
