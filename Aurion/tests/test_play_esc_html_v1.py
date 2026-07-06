"""P1-A: escHtml security gate — pragmatic grep-based contract."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

from tests.play_client_src import play_client_js, JS_ORDER


def test_esc_html_defined_in_dom_js():
    src = (WEB / "js" / "dom.js").read_text(encoding="utf-8")
    assert "function escHtml" in src
    assert "window.escHtml = escHtml" in src


def test_play_html_loads_dom_before_store():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    dom_pos = html.index("js/dom.js")
    store_pos = html.index("js/store.js")
    assert dom_pos < store_pos


def test_bundle_js_order_includes_dom():
    assert "js/dom.js" in JS_ORDER
    assert JS_ORDER.index("js/dom.js") < JS_ORDER.index("js/store.js")


def test_key_modules_use_esc_html_for_api_fields():
    bundle = play_client_js()
    assert "escHtml(" in bundle
    for mod in ("shell.js", "shell_rails.js", "attention.js", "army.js", "world.js", "quests.js", "reports.js", "first_session.js", "coach.js"):
        path = WEB / "js" / mod
        src = path.read_text(encoding="utf-8")
        assert "escHtml(" in src, f"{mod} should use escHtml for server-driven text"


def test_key_modules_use_resolve_label():
    bundle = play_client_js()
    assert "resolveLabel(" in bundle
    for mod in ("shell.js", "shell_rails.js", "attention.js", "coach.js", "first_session.js"):
        src = (WEB / "js" / mod).read_text(encoding="utf-8")
        assert "resolveLabel(" in src, f"{mod} should use resolveLabel for API labels"
