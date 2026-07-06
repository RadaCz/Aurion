"""English-only i18n contract for canonical play client (v706)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"
I18N_EN = WEB / "i18n" / "en.js"
PLAY_HTML = WEB / "play.html"

from tests.play_client_src import play_client_js, JS_ORDER


def _extract_locale_keys(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return set(re.findall(r'"([a-z][a-z0-9_.]+)"\s*:', text))


def test_i18n_en_file_exists():
    assert I18N_EN.is_file()
    assert (WEB / "js" / "i18n.js").is_file()


def test_en_has_core_keys():
    en = I18N_EN.read_text(encoding="utf-8")
    en_keys = _extract_locale_keys(I18N_EN)
    assert en_keys, "en.js must define keys"
    for key in ("tab.village", "flow.claim_reward", "session.first_victory.headline"):
        assert key in en_keys
    assert '"army.riskLabel"' in en


def test_play_html_loads_en_and_cs_i18n():
    # C7.2 KROK A: EN is default; the CS catalog is loaded too so the production switcher can toggle
    # EN<->CS without any test-only injection. en.js + cs.js must load before i18n.js + store.js.
    html = PLAY_HTML.read_text(encoding="utf-8")
    assert "i18n/en.js" in html
    assert "i18n/cs.js" in html
    en_pos = html.index("i18n/en.js")
    cs_pos = html.index("i18n/cs.js")
    i18n_pos = html.index("js/i18n.js")
    store_pos = html.index("js/store.js")
    assert en_pos < cs_pos < i18n_pos < store_pos


def test_locale_switcher_present_in_play_html():
    # a real production EN|CS switcher must exist in the topbar (not console-only).
    html = PLAY_HTML.read_text(encoding="utf-8")
    assert "localeSwitch" in html
    assert 'data-testid="locale-switch-cs"' in html
    assert 'data-testid="locale-switch-en"' in html


def test_bundle_exposes_t_and_resolve_label():
    bundle = play_client_js()
    assert "window.t = t" in bundle or "function t(" in bundle
    assert "resolveLabel" in bundle
    assert "getLocale" in bundle
    assert "bldName" in bundle and "resName" in bundle


def test_bundle_js_order_en_only():
    assert JS_ORDER[0] == "i18n/en.js"
    assert JS_ORDER[1] == "js/i18n.js"
    assert "i18n/cs.js" not in JS_ORDER
