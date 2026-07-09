"""Primary nav tabs are real <button>s, not <div>s (UI audit #17/#47).

The four primary tabs (Village/Map/Army/Reports) were <div data-tab> — not
keyboard-focusable, no Enter/Space activation, no button semantics for AT. The
More button and every secondary entry were already <button>; this makes the
primaries consistent. Click delegation (app.js closest('.tab[data-tab]')) and
the active-state toggle (classList 'on') work identically on buttons, and the
guards assert on the data-tab attribute, not the tag. Static contracts.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _nav_block() -> str:
    html = (WEB / "play.html").read_text(encoding="utf-8")
    start = html.index('id="tabs"')
    end = html.index('id="navMoreMenu"')
    return html[start:end]


def test_primary_tabs_are_buttons():
    block = _nav_block()
    for tab in ("village", "map", "army", "reports"):
        m = re.search(r'<(\w+)[^>]*data-tab="' + tab + r'"', block)
        assert m, f"primary tab {tab} not found in nav"
        assert m.group(1) == "button", f"primary tab {tab} must be a <button>, got <{m.group(1)}>"


def test_no_div_tab_with_data_tab_in_primary_nav():
    block = _nav_block()
    assert '<div class="tab' not in block, "no <div class=tab> may carry a primary data-tab entry"


def _tag_opening(block: str, tab: str) -> str:
    """The opening `<button ...>` for a given data-tab (clamped so the first tab
    doesn't wrap negative-index slices around to the end of the string)."""
    i = block.index('data-tab="' + tab + '"')
    return block[max(0, i - 120):i]


def test_primary_tab_buttons_have_type_button():
    block = _nav_block()
    # every primary tab element is an explicit type="button" (never a submit)
    for tab in ("village", "map", "army", "reports"):
        assert 'type="button"' in _tag_opening(block, tab), f"primary tab {tab} needs type=button"


def test_active_tab_keeps_on_class():
    block = _nav_block()
    assert "tab on" in _tag_opening(block, "village"), "village tab keeps the active 'on' class"
