from __future__ import annotations

from tools.ui_runtime_console_p1_repair_gate_v1 import classify_console_p1_repair, run_ui_runtime_console_p1_repair_gate


def test_ui_runtime_console_p1_repair_gate_passes_v1(tmp_path) -> None:
    doc = run_ui_runtime_console_p1_repair_gate(report_dir=tmp_path)
    assert doc["schema"] == "ui_runtime_console_p1_repair_gate_v1"
    assert doc["verdict"] == "UI_RUNTIME_CONSOLE_P1_REPAIR_READY"
    assert doc["ok"] is True
    assert doc["console_p1_repair_score"] == 100
    assert doc["failed_steps"] == []


def test_ui_runtime_console_p1_repair_classification_v1() -> None:
    assert classify_console_p1_repair(100, []) == "UI_RUNTIME_CONSOLE_P1_REPAIR_READY"
    assert classify_console_p1_repair(90, ["runtime_gate_prints_errors"]) == "UI_RUNTIME_CONSOLE_P1_REPAIR_NEEDS_P1"
    assert classify_console_p1_repair(90, ["market_list_offers_returns_after_success"]) == "UI_RUNTIME_CONSOLE_P1_REPAIR_BLOCKED"
    assert classify_console_p1_repair(40, []) == "UI_RUNTIME_CONSOLE_P1_REPAIR_BLOCKED"
