from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
POLISH = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_polish_v31.js"


def test_ui_scene_polish_file_and_load_order_v31() -> None:
    index = INDEX.read_text(encoding="utf-8")
    assert POLISH.is_file()
    assert "ui/modules/ui_scene_director_v28.js" in index
    assert "ui/modules/ui_scene_polish_v31.js" in index
    assert index.index("ui/modules/ui_scene_polish_v31.js") > index.index("ui/modules/ui_scene_director_v28.js")


def test_ui_scene_polish_is_ui_only_v31() -> None:
    text = POLISH.read_text(encoding="utf-8")
    forbidden = ("fetch(", "XMLHttpRequest", "sendBeacon", "/api/game/command", "/api/game/beta/start")
    for token in forbidden:
        assert token not in text


def test_ui_scene_polish_surfaces_exist_v31() -> None:
    text = POLISH.read_text(encoding="utf-8")
    for token in (
        "aurionVillageFirstScenePolish",
        "aurionMapFirstScenePolish",
        "aurionQuestRewardPolish",
        "aurionReportRewardPolish",
        "polishVillageScene",
        "polishMapScene",
        "polishQuestReportReward",
        "window.AurionScenePolish",
    ):
        assert token in text


def test_ui_scene_polish_reapplies_over_dynamic_dom_v31() -> None:
    text = POLISH.read_text(encoding="utf-8")
    assert "MutationObserver" in text
    assert "setInterval" in text
    assert "applyScenePolish" in text
    assert "requestAnimationFrame" in text


def test_ui_scene_polish_player_copy_contract_v31() -> None:
    text = POLISH.read_text(encoding="utf-8")
    for phrase in (
        "Build the village before expanding.",
        "Explore one nearby tile.",
        "Use quests as the first-day task list.",
        "Result, proof, replay and next choice.",
    ):
        assert phrase in text


def test_ui_scene_polish_reports_runtime_loop_copy_v33() -> None:
    text = POLISH.read_text(encoding="utf-8")
    for phrase in ("Result", "proof", "replay", "Next click", "result needs evidence"):
        assert phrase in text
