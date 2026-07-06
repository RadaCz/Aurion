from __future__ import annotations

from tools.ui_runtime_flow_p1_repair_gate_v1 import classify_runtime_flow_p1_repair, run_ui_runtime_flow_p1_repair_gate


def test_ui_runtime_flow_p1_repair_gate_passes_v1(tmp_path) -> None:
    doc = run_ui_runtime_flow_p1_repair_gate(report_dir=tmp_path)
    assert doc["schema"] == "ui_runtime_flow_p1_repair_gate_v1"
    assert doc["verdict"] == "UI_RUNTIME_FLOW_P1_REPAIR_READY"
    assert doc["ok"] is True
    assert doc["failed_steps"] == []
    assert doc["runtime_flow_p1_repair_score"] == 100
    assert doc["repaired_v32_failed_steps"] == ["single_scene_contract", "reports_loop_linked"]


def test_ui_runtime_flow_p1_repair_classification_v1() -> None:
    assert classify_runtime_flow_p1_repair(100, []) == "UI_RUNTIME_FLOW_P1_REPAIR_READY"
    assert classify_runtime_flow_p1_repair(90, ["reports_loop_copy_has_result_proof_replay_next"]) == "UI_RUNTIME_FLOW_P1_REPAIR_NEEDS_WORK"
    assert classify_runtime_flow_p1_repair(90, ["runtime_gate_requires_expected_main_panel"]) == "UI_RUNTIME_FLOW_P1_REPAIR_BLOCKED"
    assert classify_runtime_flow_p1_repair(50, []) == "UI_RUNTIME_FLOW_P1_REPAIR_BLOCKED"
