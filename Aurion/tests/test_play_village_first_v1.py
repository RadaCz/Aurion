from tests.play_client_src import play_client_js, play_html

PLAY = play_client_js()
HTML = play_html()


def test_game_shell_without_legacy_strips():
    assert "game-shell" in HTML
    assert "rail-collapse-default" in HTML
    assert "legacy-on" not in HTML
    assert 'id="activityRail"' in HTML
    assert 'id="attentionRail"' in HTML
    assert 'id="inspectorDrawer"' in HTML
    assert "game-nav-bar" in HTML


def test_village_scene_and_inspector():
    assert "function renderBuildingInspector" in PLAY
    assert "function selectBuildingPlot" in PLAY
    assert "isoField" in PLAY
    assert "isoCenter" in PLAY
    assert "inspector-drawer" in PLAY or "inspectorDrawer" in PLAY


def test_attention_director_rails():
    assert "function renderActivityRail" in PLAY
    assert "function renderAttentionRail" in PLAY
    assert "function renderInspectorPanel" in PLAY
    assert "function renderGameShell" in PLAY
    assert "rails.opportunity" in PLAY


def test_assets_module():
    assert "function buildingSpriteHtml" in PLAY
    assert "assets/assets.json" in PLAY


def test_no_early_map_tab_hijack():
    assert "switchTab(\"map\")" in PLAY
    src = PLAY
    assert "_initialTabSet" not in src or "isEarlyActionPhase()" not in src.split("_initialTabSet")[0][-800:]


def test_use_legacy_strips_flag():
    assert "useLegacyStrips" in PLAY
