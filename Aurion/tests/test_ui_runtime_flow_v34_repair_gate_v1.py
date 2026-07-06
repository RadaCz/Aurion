from __future__ import annotations

from pathlib import Path

from tools.ui_runtime_flow_v34_repair_gate_v1 import classify_v34_repair, run_v34_repair_gate

ROOT = Path(__file__).resolve().parents[1]
DIRECTOR = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_director_v28.js"
RUNTIME_GATE = ROOT / "tools" / "ui_runtime_flow_gate_v1.py"


def test_v34_repair_gate_passes_v1(tmp_path: Path) -> None:
    doc = run_v34_repair_gate(report_dir=tmp_path)
    assert doc["schema"] == "ui_runtime_flow_v34_repair_gate_v1"
    assert doc["verdict"] == "UI_RUNTIME_FLOW_V34_REPAIR_READY"
    assert doc["ok"] is True
    assert doc["v34_repair_score"] == 100
    assert doc["failed_steps"] == []


def test_v34_scene_director_has_runtime_loop_panel_v1() -> None:
    js = DIRECTOR.read_text(encoding="utf-8")
    assert "aurionRuntimeSceneLoopPanel" in js
    assert "RUNTIME_LOOP_COPY" in js
    assert "applySceneMainHardening" in js
    assert "forceMainPanelVisible" in js
    assert "Result → proof → replay → next click" in js


def test_v34_runtime_gate_checks_repair_panel_v1() -> None:
    src = RUNTIME_GATE.read_text(encoding="utf-8")
    assert "aurionRuntimeSceneLoopPanel" in src
    assert '"map": ("mapCard", "aurionRuntimeSceneLoopPanel")' in src
    assert '"reports": ("reportsWrap", "aurionRuntimeSceneLoopPanel")' in src
    assert "baseVisible" in src
    assert "Array.from(el.children" in src


def test_v34_repair_classification_v1() -> None:
    assert classify_v34_repair(100, []) == "UI_RUNTIME_FLOW_V34_REPAIR_READY"
    assert classify_v34_repair(80, ["runtime_gate_child_visibility_fallback"]) == "UI_RUNTIME_FLOW_V34_REPAIR_NEEDS_P1"
    assert classify_v34_repair(80, ["runtime_loop_panel_present"]) == "UI_RUNTIME_FLOW_V34_REPAIR_BLOCKED"
