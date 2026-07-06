from pathlib import Path

from tests.play_client_src import JS_ORDER, play_client_js, play_html

ROOT = Path(__file__).resolve().parents[1]


def test_play_shell_is_modular():
    html = play_html()
    assert len(html.splitlines()) < 260
    assert "play.css" in html
    assert 'id="gameShell"' in html
    assert 'id="primaryScene"' in html
    assert "i18n/en.js" in html
    for rel in JS_ORDER:
        assert (ROOT / "aurion_web" / rel).is_file()


def test_play_client_preserves_no_village_guard():
    src = play_client_js()
    assert "function statusHasVillage()" in src
    assert "function repairMissingVillage()" in src
    assert "village.startTitle" in src


def test_play_client_preserves_api_post_confirm():
    src = play_client_js()
    assert "async function apiPostConfirm" in src
    assert "lastRejId()" in src
