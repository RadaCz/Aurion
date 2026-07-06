"""Travian day-7 surface gate — market, marches, troop matrix, map filters."""

from pathlib import Path

from tests.play_client_src import play_client_js

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_travian_day7_surface_pass():
    play = play_client_js()
    assert "marches-dock" in play or "marchesDock" in play
    assert "renderMarchesDock" in _read("js/marches_dock.js")
    assert "market-modal" in _read("js/market.js")
    assert "renderTroopMatrix" in _read("js/combat.js")
    assert "map-filter-owned" in _read("js/world.js") or 'map-filter-"+d.k' in _read("js/world.js")
    assert "map-filter-dungeon" in _read("js/world.js") or "filterDungeon" in _read("i18n/en.js")
    assert "notification-drawer" in _read("js/notifications.js")
    assert "vsUiHidden" in _read("js/shell_rails.js")
    assert "first_combat_done" in _read("js/shell_rails.js")
