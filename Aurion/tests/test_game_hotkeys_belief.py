import pathlib


def _read(rel: str) -> str:
    p = pathlib.Path(__file__).resolve().parents[1] / rel
    return p.read_text(encoding='utf-8', errors='strict')


def test_hotkeys_module_exists_and_is_included() -> None:
    html = _read('clients/game_api/web_ui/index.html')
    assert 'ui/modules/ui_hotkeys.js' in html

    mod = _read('clients/game_api/web_ui/ui/modules/ui_hotkeys.js')
    assert 'aurion.ui.last_replay_ready.v1' in mod
    assert "keydown" in mod
    # Key binding contract: press R opens last replay-ready report
    assert "'r'" in mod or '"r"' in mod
    assert '__ui_reports_openReport' in mod
    # Replay step hotkeys (J/K) and overlay toggle (O)
    assert 'arrowleft' in mod.lower() or 'arrowright' in mod.lower() or "'j'" in mod or '"j"' in mod
    assert "'k'" in mod or '"k"' in mod
    assert "'o'" in mod or '"o"' in mod
    assert 'aurion.ui.replay_overlay_visible.v1' in mod

    # v195: replay autoplay ergonomics
    assert 'aurion.ui.replay_speed.v1' in mod
    assert "'p'" in mod or '"p"' in mod
    assert "'1'" in mod or '"1"' in mod
    assert "'2'" in mod or '"2"' in mod
    assert 'replayTogglePlay' in mod
    assert 'replaySetSpeed' in mod
