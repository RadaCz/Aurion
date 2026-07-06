from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
DIRECTOR = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_scene_director_v28.js"


def test_scene_director_script_is_loaded_after_stage_shell_v1() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert "ui/modules/ui_stage_shell_v26.js" in html
    assert "ui/modules/ui_scene_director_v28.js" in html
    assert html.index("ui/modules/ui_stage_shell_v26.js") < html.index("ui/modules/ui_scene_director_v28.js")


def test_scene_director_is_ui_only_and_has_no_backend_calls_v1() -> None:
    js = DIRECTOR.read_text(encoding="utf-8")
    for token in ("fetch(", "XMLHttpRequest", "sendBeacon", "/api/game/command", "/api/game/beta/start"):
        assert token not in js


def test_scene_director_has_five_scene_model_and_runtime_reapply_v1() -> None:
    js = DIRECTOR.read_text(encoding="utf-8")
    assert "SCENES" in js
    for scene in ("village", "map", "quests", "reports", "more"):
        assert scene in js
    assert "applySceneLayout" in js
    assert "MutationObserver" in js
    assert "setInterval" in js


def test_scene_director_preserves_core_panels_and_advanced_more_v1() -> None:
    js = DIRECTOR.read_text(encoding="utf-8")
    for element_id in ("villageSceneCard", "villageHomeCard", "mapCard", "questsCard", "reportsWrap"):
        assert element_id in js
    for element_id in ("heroWrap", "marketCard", "allianceCard", "tickSummaryCard"):
        assert element_id in js
    assert "window.AurionSceneDirector" in js


def test_scene_director_v33_runtime_p1_repair_controls_leftover_dashboard_surfaces_v1() -> None:
    js = DIRECTOR.read_text(encoding="utf-8")
    for element_id in ("dungeonNearbyBox", "inboxWrap", "inboxCard", "inventoryBox", "dungeonBox", "expeditionBox"):
        assert element_id in js
    assert "LEFTOVER_DASHBOARD_SURFACES" in js
    assert "applyLegacyLeftoverLayout" in js
    assert 'body.aurion-scene-director[data-scene="map"] #mapCard' in js
    assert 'body.aurion-scene-director[data-scene="reports"] #reportsWrap' in js
    assert 'body.aurion-scene-director:not([data-scene="map"]) #dungeonNearbyBox' in js
