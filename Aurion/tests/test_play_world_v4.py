from tests.play_client_src import play_client_js, play_html

PLAY = play_client_js()
HTML = play_html()


def test_travel_module_loaded():
    assert "js/travel.js" in HTML
    assert "function activeTravels" in PLAY
    assert "function formatTravelLine" in PLAY
    assert "function travelOverlayForTile" in PLAY


def test_world_map_v4_features():
    assert "map-march-banner" in PLAY
    assert "has-march" in PLAY
    assert "travelOverlayForTile" in PLAY
    assert "/api/game/ui/world" in PLAY
    assert "MAP_RADIUS_DEFAULT" in PLAY or "mapViewRadius" in PLAY
    assert "map-detail-zone" in PLAY


def test_world_target_cards_fail_closed_without_action():
    assert "if(!tgt || !tgt.tile) return null" in PLAY
    assert "tgt.action&&typeof tgt.action.api" in PLAY
    assert "if(card) cards.appendChild(card)" in PLAY


def test_building_assets_resolve_relative_to_manifest():
    assert 'startsWith("assets/")' in PLAY
    assert "new URL(path, document.baseURI).href" in PLAY
    assert "assets/assets.json" in PLAY


def test_activity_rail_marches():
    assert "rails.marches" in PLAY
    assert "rails.siege" in PLAY
    assert "formatTravelLine" in PLAY


def test_ui_home_fetched_on_refresh():
    assert "/api/game/ui/home" in PLAY
    assert "S.uiHome" in PLAY


def test_map_i18n_labels():
    assert "map.selectedTile" in PLAY
    assert "army.targetsTitle" in PLAY


def test_attention_depth_systems():
    assert "rails.systems" in PLAY
    assert "midgameFlowAction" in PLAY
