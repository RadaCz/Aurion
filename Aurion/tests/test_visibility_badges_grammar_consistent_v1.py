"""Visibility-of-depth badge grammar consistency guard (2026-07-14 arch guard).

Round-2 shipped 6 colour-typed badges + 1 tier chip across the game to
close owner's "existing depth reads as a form" directive. All follow the
same visual grammar:
  - small-caps font-variant + Georgia serif (looks premium, matches HUD)
  - 6px border-radius (matches the .ds-chip family)
  - 10-10.5px font-size, weight 800

This guard test enforces that any future badge (or a refactor of an
existing one) keeps the shared grammar. A drift here would break the
"reads as one system" property owner explicitly asked for.

Design decision (2026-07-13, Round 2): six badges live in play.css
(closer to game-specific surfaces); one badge (expedition tier) lives in
aurion-design-system.css because it was authored under the design-system
umbrella. Both files load on play.html so either placement works — the
guard covers both files.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Every base badge selector shipped in Round 2 + Round 3 + follow-ups.
BADGE_BASE_SELECTORS = [
    "army-role-badge",
    "expedition-tier-badge",
    "village-role-badge",
    "hero-class-badge",
    "squad-ws-tier-chip",
    "report-verdict-badge",
    "research-tier-badge",
]


def _all_css() -> str:
    play = (ROOT / "aurion_web" / "play.css").read_text(encoding="utf-8")
    ds = (ROOT / "aurion_web" / "aurion-design-system.css").read_text(encoding="utf-8")
    return play + "\n\n" + ds


def _base_selector_body(css: str, selector: str) -> str:
    m = re.search(r"\." + re.escape(selector) + r"\s*\{([^}]+)\}", css)
    assert m, f"base selector .{selector} missing from CSS (looked in play.css + aurion-design-system.css)"
    return m.group(1).replace("\n", " ")


def test_every_badge_has_a_base_selector_v1() -> None:
    """Presence check — every named badge must have a base CSS class."""
    css = _all_css()
    for sel in BADGE_BASE_SELECTORS:
        _base_selector_body(css, sel)


def test_every_badge_uses_small_caps_v1() -> None:
    """Visual grammar — small-caps font-variant makes labels feel HUD-like."""
    css = _all_css()
    for sel in BADGE_BASE_SELECTORS:
        body = _base_selector_body(css, sel)
        assert "small-caps" in body, f".{sel} missing font-variant:small-caps"


def test_every_badge_uses_georgia_serif_v1() -> None:
    """Visual grammar — serif font matches the game HUD's premium feel."""
    css = _all_css()
    for sel in BADGE_BASE_SELECTORS:
        body = _base_selector_body(css, sel)
        assert "Georgia" in body, f".{sel} missing Georgia serif in font-family"


def test_every_badge_has_border_radius_6_v1() -> None:
    """Visual grammar — border-radius:6px unifies with .ds-chip family.
    Accepts either `border-radius:6px` (play.css style) or `border-radius: 6px`
    (design-system.css style)."""
    css = _all_css()
    for sel in BADGE_BASE_SELECTORS:
        body = _base_selector_body(css, sel)
        assert re.search(r"border-radius\s*:\s*6px", body), (
            f".{sel} missing border-radius:6px"
        )


def test_every_badge_declares_font_weight_800_v1() -> None:
    """Visual grammar — bold-800 for badge text stays consistent."""
    css = _all_css()
    for sel in BADGE_BASE_SELECTORS:
        body = _base_selector_body(css, sel)
        assert re.search(r"font-weight\s*:\s*800", body), (
            f".{sel} missing font-weight:800"
        )
