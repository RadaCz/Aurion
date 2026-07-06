from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
STAGE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_stage_shell_v26.js"


def test_stage_shell_script_is_loaded_after_existing_ui_modules():
    html = INDEX.read_text(encoding="utf-8")
    assert 'ui/modules/ui_stage_shell_v26.js' in html
    assert html.index('ui/modules/ui_hotkeys.js') < html.index('ui/modules/ui_stage_shell_v26.js')


def test_stage_shell_is_ui_only_and_has_no_mutating_fetches():
    js = STAGE.read_text(encoding="utf-8")
    assert 'fetch(' not in js
    assert 'XMLHttpRequest' not in js
    assert 'sendBeacon' not in js
    assert 'POST' not in js


def test_stage_shell_provides_five_primary_panes_and_hides_debug_surfaces():
    js = STAGE.read_text(encoding="utf-8")
    for pane in ['village', 'map', 'quests', 'reports', 'more']:
        assert pane in js
    for selector in ['#actionBar', '#devConsoleBox', '#doctorWrap', '#statusOut']:
        assert selector in js


def test_stage_shell_keeps_existing_tab_ids_and_core_cards():
    html = INDEX.read_text(encoding="utf-8")
    js = STAGE.read_text(encoding="utf-8")
    for element_id in ['tab_map', 'tab_village', 'tab_inbox', 'tab_reports', 'tab_more']:
        assert f'id="{element_id}"' in html
    for element_id in ['villageSceneCard', 'villageHomeCard', 'mapCard', 'questsCard', 'reportsWrap']:
        assert f'#{element_id}' in js
