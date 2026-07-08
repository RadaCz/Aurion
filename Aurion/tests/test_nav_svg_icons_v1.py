"""Fáze 1 — nav completes the SVG icon set (#38).

The bottom nav was mostly SVG (ui-ic-tab-*) with two emoji stragglers
(expedition 🧭, research 🔬) and a market tab whose icon class was referenced
but never defined (a blank button). One set, no emoji in the nav.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_nav_has_no_emoji_spans():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    assert "nav-emoji" not in html, "nav must use the ui-ic SVG set, not emoji spans"


def test_missing_tab_icons_defined():
    material = (WEB / "aurion-material.css").read_text(encoding="utf-8")
    for cls in ("ui-ic-tab-market", "ui-ic-tab-expedition", "ui-ic-tab-research"):
        assert f".{cls}" in material, f"{cls} icon missing from the set"
        seg = material.split(f".{cls}", 1)[1][:400]
        assert "data:image/svg+xml" in seg, f"{cls} must be an SVG data URI (no bitmaps)"
