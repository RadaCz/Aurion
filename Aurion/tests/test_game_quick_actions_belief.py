import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    p = ROOT / rel
    assert p.exists(), f"Missing file: {rel}"
    return p.read_text(encoding="utf-8")


def test_map_sidebar_has_quick_actions_card_and_script_order():
    html = _read("clients/game_api/web_ui/index.html")
    assert "id=\"quickActionsCard\"" in html
    assert "ui/modules/ui_quick_actions.js" in html
    # Belief anchor: card label and deterministic action strings
    assert "Quick actions" in html
    assert "map:attack:npc:safe" in html or "data-qa=\"map:attack:npc:safe\"" in html
    # v190: loop glue anchors
    assert "quickActionsLoopMeta" in html
    assert "aurion.ui.last_action.v1" in html
    assert "aurion.ui.pending_action.v1" in html


def test_tabs_move_quick_actions_in_map_and_village():
    js = _read("clients/game_api/web_ui/ui/ui_tabs_impl.js")
    assert "move(\"quickActionsCard\"" in js


def test_quick_actions_module_exports_refresh_and_uses_cta_executor():
    js = _read("clients/game_api/web_ui/ui/modules/ui_quick_actions.js")
    assert "window.__ui_quick_actions_refresh" in js
    assert "__ui_map_executeCtaAction" in js
    # Expected actions are present
    for a in ["map:attack:npc:safe", "dungeon:raid:safe", "map:claim:best", "map:scan:8"]:
        assert a in js
    # v190: loop glue keys
    assert "aurion.ui.last_action.v1" in js
    assert "aurion.ui.pending_action.v1" in js
