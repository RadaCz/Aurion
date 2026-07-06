"""play.html must not contain UTF-8 misread as Latin-1 mojibake (Windows shell icons)."""

from pathlib import Path

import pytest

pytestmark = [pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
PLAY_HTML = ROOT / "aurion_web" / "play.html"

# Common mojibake prefixes when emoji/UTF-8 is mis-decoded on Windows.
_MOJIBAKE_NEEDLES = ("ðŸ", "âš", "â€", "Ã", "Å")


def test_play_html_no_mojibake_patterns():
    html = PLAY_HTML.read_text(encoding="utf-8")
    hits = [n for n in _MOJIBAKE_NEEDLES if n in html]
    assert not hits, f"play.html contains mojibake patterns: {hits}"


def test_play_html_declares_utf8_charset():
    html = PLAY_HTML.read_text(encoding="utf-8").lower()
    assert 'charset="utf-8"' in html or "charset=utf-8" in html
