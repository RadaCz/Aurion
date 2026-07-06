from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_ui_layout_exports_play_layout_function_v1():
    path = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_layout.js"
    text = path.read_text(encoding="utf-8")

    assert "window.__ui_applyPlayLayout" in text
    assert "function _applyPlay()" in text
    assert "function _applyDev()" in text

    apply_play_pos = text.index("function _applyPlay()")
    apply_dev_pos = text.index("function _applyDev()")
    public_hook_pos = text.index("window.__ui_applyPlayLayout")

    assert apply_play_pos < apply_dev_pos < public_hook_pos
