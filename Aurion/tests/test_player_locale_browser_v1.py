"""P2: EN-default client with a real EN|CS locale switch (C7.2 KROK A)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

from tests.play_client_src import play_client_js


def test_en_default_with_cs_switch_wiring():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    bundle = play_client_js()
    assert "i18n/cs.js" in html                    # CS catalog available
    assert 'data-testid="locale-switch-cs"' in html  # real production switcher
    assert "getLocale" in bundle and "setLocale" in bundle
    assert "aurion.locale" in bundle               # localStorage persistence
    assert 'data-i18n="tab.village"' in html
    assert 'data-i18n="tab.army"' in html
    assert "play-uix.css" in html
