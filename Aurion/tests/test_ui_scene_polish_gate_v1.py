from __future__ import annotations

from tools.ui_scene_polish_gate_v1 import classify_scene_polish, run_ui_scene_polish_gate


def test_ui_scene_polish_gate_passes_v1(tmp_path) -> None:
    doc = run_ui_scene_polish_gate(report_dir=tmp_path)
    assert doc["schema"] == "ui_scene_polish_gate_v1"
    assert doc["verdict"] == "SCENE_POLISH_READY"
    assert doc["ok"] is True
    assert doc["scene_polish_score"] == 100
    assert doc["failed_steps"] == []


def test_ui_scene_polish_gate_classification_v1() -> None:
    assert classify_scene_polish(100, []) == "SCENE_POLISH_READY"
    assert classify_scene_polish(80, ["observer_and_refresh_present"]) == "SCENE_POLISH_NEEDS_P1_POLISH"
    assert classify_scene_polish(80, ["village_first_scene_polish"]) == "SCENE_POLISH_BLOCKED"
    assert classify_scene_polish(50, []) == "SCENE_POLISH_BLOCKED"
