from __future__ import annotations

from pathlib import Path

from tools.first_day_guide_gate_v1 import classify_first_day_guide, run_first_day_guide_gate

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
GUIDE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_first_day_guide_v36.js"


def test_first_day_guide_script_is_loaded_after_scene_polish_v1() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert "ui/modules/ui_scene_polish_v31.js" in html
    assert "ui/modules/ui_first_day_guide_v36.js" in html
    assert html.index("ui/modules/ui_scene_polish_v31.js") < html.index("ui/modules/ui_first_day_guide_v36.js")


def test_first_day_guide_is_ui_only_v1() -> None:
    js = GUIDE.read_text(encoding="utf-8")
    for token in ("fetch(", "XMLHttpRequest", "sendBeacon", "/api/game/command", "/api/game/session/start", "POST"):
        assert token not in js


def test_first_day_guide_has_five_scene_human_proxy_loop_v1() -> None:
    js = GUIDE.read_text(encoding="utf-8")
    assert "window.AurionFirstDayGuide" in js
    assert "MutationObserver" in js
    for scene in ("village", "map", "quests", "reports", "more"):
        assert scene in js
    for token in ("action", "reward", "report", "proof", "replay", "next click", "Reward to look for"):
        assert token in js


def test_first_day_guide_gate_passes_v1(tmp_path: Path) -> None:
    doc = run_first_day_guide_gate(report_dir=tmp_path)
    assert doc["schema"] == "first_day_guide_gate_v1"
    assert doc["verdict"] == "FIRST_DAY_GUIDE_READY"
    assert doc["ok"] is True
    assert doc["first_day_guide_score"] == 100
    assert doc["failed_steps"] == []


def test_first_day_guide_classification_v1() -> None:
    assert classify_first_day_guide(100, []) == "FIRST_DAY_GUIDE_READY"
    assert classify_first_day_guide(90, ["player_pain_copy_present"]) == "FIRST_DAY_GUIDE_NEEDS_P1_POLISH"
    assert classify_first_day_guide(90, ["action_reward_report_next_loop"]) == "FIRST_DAY_GUIDE_BLOCKED"
    assert classify_first_day_guide(60, []) == "FIRST_DAY_GUIDE_BLOCKED"
