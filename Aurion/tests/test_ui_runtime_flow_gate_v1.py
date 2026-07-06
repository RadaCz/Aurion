from __future__ import annotations

from pathlib import Path

from tests._helpers.cmd_text import read_root_cmd
from tools.ui_runtime_flow_gate_v1 import classify_runtime_flow

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "ui_runtime_flow_gate_v1.py"
CMD = ROOT / "RUN_UI_RUNTIME_FLOW_GATE.cmd"
SH = ROOT / "RUN_UI_RUNTIME_FLOW_GATE.sh"
DOC = ROOT / "docs" / "V32_UI_RUNTIME_FLOW_GATE.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_runtime_flow_gate_tool_exists_v1() -> None:
    src = _read(TOOL)
    assert "ui_runtime_flow_gate_v1" in src
    assert "UI_RUNTIME_FLOW_READY" in src
    assert "run_ui_runtime_flow_gate" in src


def test_runtime_flow_gate_supports_screenshot_evidence_v1() -> None:
    src = _read(TOOL)
    lowered = src.lower()
    assert "screenshot" in lowered
    assert "page.screenshot" in lowered
    assert "screenshots_enabled" in src
    assert "--no-screenshots" in src


def test_runtime_flow_gate_clicks_real_player_scenes_v1() -> None:
    src = _read(TOOL)
    for scene in ("village", "map", "quests", "reports", "more"):
        assert scene in src
    for selector in ("#tab_village", "#tab_map", "#tab_inbox", "#tab_reports", "#tab_more"):
        assert selector in src
    assert "#btnStartGuest" in src
    assert "AurionStageShell" in src
    assert "AurionSceneDirector" in src
    assert "AurionScenePolish" in src


def test_runtime_flow_gate_local_dryrun_scripts_v1() -> None:
    cmd = read_root_cmd("RUN_UI_RUNTIME_FLOW_GATE.cmd")
    sh = _read(SH)
    assert "tools.ui_runtime_flow_gate_v1" in cmd
    assert "--local-dryrun" in cmd
    assert "reports\\ui_runtime_flow" in cmd or "reports/ui_runtime_flow" in cmd
    assert "tools.ui_runtime_flow_gate_v1" in sh
    assert "--local-dryrun" in sh


def test_runtime_flow_gate_docs_explain_ops_contract_v1() -> None:
    doc = _read(DOC)
    assert "UI_RUNTIME_FLOW_READY" in doc
    assert "Playwright" in doc
    assert "screenshots" in doc.lower()
    assert "OPS/UI" in doc


def test_runtime_flow_gate_classification_v1() -> None:
    assert classify_runtime_flow(100, []) == "UI_RUNTIME_FLOW_READY"
    assert classify_runtime_flow(90, ["village_loop_linked"]) == "UI_RUNTIME_FLOW_NEEDS_P1_POLISH"
    assert classify_runtime_flow(90, ["single_scene_contract"]) == "UI_RUNTIME_FLOW_BLOCKED"
    assert classify_runtime_flow(50, []) == "UI_RUNTIME_FLOW_BLOCKED"


def test_runtime_flow_gate_v33_requires_expected_main_panel_per_scene_v1() -> None:
    src = _read(TOOL)
    assert "_EXPECTED_MAIN_BY_SCENE" in src
    for element_id in ("villageSceneCard", "mapCard", "questsCard", "reportsWrap"):
        assert element_id in src
    assert "_scene_has_expected_main" in src
    assert "visible_major_count\") is not None" in src
