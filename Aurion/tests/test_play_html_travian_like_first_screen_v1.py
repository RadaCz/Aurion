from pathlib import Path

from tests.play_client_src import play_client_js

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

PLAY = play_client_js()


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_village_tab_is_first():
    idx = PLAY.index('id="tabs"')
    block = PLAY[idx:idx + 600]
    first_tab = block.index('data-tab="village"')
    map_tab = block.index('data-tab="map"')
    reports_tab = block.index('data-tab="reports"')
    assert first_tab < map_tab < reports_tab


def test_army_tab_redirects_to_barracks():
    assert 'selectBuildingPlot("barracks")' in PLAY or "selectBuildingPlot('barracks')" in PLAY


def test_army_training_is_locked_before_barracks():
    assert "army.needBarracks" in PLAY
    assert "canTrain" in PLAY
    assert "b.disabled=!canTrain" in PLAY


def test_taskmaster_hides_full_quest_wall_by_default():
    assert "S.showAllQuests" in PLAY
    assert "quests.showAll" in PLAY
    assert "quests.firstDay" in PLAY


def test_taskmaster_dock_wired():
    assert 'data-testid="taskmaster-dock"' in PLAY
    assert "taskmaster_dock.js" in PLAY
    assert "renderTaskmasterDock" in PLAY


def test_render_army_locked():
    assert "renderArmyLocked" in PLAY
    assert "army-panel-locked" in PLAY


def test_map_stale_while_revalidate():
    world = _read("js/world.js")
    assert "paintMapFromData" in world
    assert "hadCache" in world
    assert "map-refresh-badge" in world or "map.refreshing" in world


def test_kingdom_meta_gate():
    assert "shouldShowKingdomMeta" in PLAY


def test_village_field_cards():
    village = _read("js/village.js")
    assert "village-field-cards" in village
    assert "field-node" in village
