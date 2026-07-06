from pathlib import Path


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_portal_play_links_to_autostart():
    """Player-belief contract: landing "Play Game" must autostart."""
    root = Path(__file__).resolve().parents[1]
    html = _read_text(root / "aurion_web" / "index.html")
    assert "href=\"/game/?autostart=1\"" in html


def test_game_launcher_autostart_uses_same_tab_navigation():
    """Player-belief contract: autostart must not depend on popups."""
    root = Path(__file__).resolve().parents[1]
    html = _read_text(root / "aurion_web" / "game" / "index.html")
    # autostart query param must exist
    assert "autostart" in html
    # same-tab open must exist to avoid popup blockers
    assert "window.location.assign" in html


def test_game_ui_map_side_slot_contains_first_quest_and_markers():
    """Player-belief contract: map view shows immediate CTA and targets."""
    root = Path(__file__).resolve().parents[1]
    tabs = _read_text(root / "clients" / "game_api" / "web_ui" / "ui" / "ui_tabs_impl.js")
    # First quest CTA must be moved into side slot for Map
    assert "move(\"firstQuestPanel\"" in tabs
    # Marker list card must exist and be movable
    assert "markerList" in tabs or "marker" in tabs
