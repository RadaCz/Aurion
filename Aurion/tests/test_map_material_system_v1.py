"""Material design system — map reference screen (art-direction gate).

Owner-approved direction (2026-07-08): parchment/wood/stone via SVG patterns
(no bitmaps), gold accent ONLY on the primary CTA, ownership colors mine-blue /
enemy-crimson, one SVG icon set. The map is the reference screen; these guards
pin the system so later screens build on the same tokens.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_material_css_linked_and_tokens_defined():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    assert "aurion-material.css" in html, "play.html must load the material system stylesheet"
    css = (WEB / "aurion-material.css").read_text(encoding="utf-8")
    for token in ("--mat-parchment", "--mat-ink", "--mat-wood", "--mat-stone",
                  "--owner-mine", "--owner-enemy"):
        assert token in css, f"material token {token} missing"


def test_ownership_colors_not_gold():
    """Mine = blue ring, enemy = crimson — gold stays reserved for the primary CTA."""
    css = (WEB / "aurion-material.css").read_text(encoding="utf-8")
    assert ".tile.me" in css and "--owner-mine" in css
    me_block = css.split(".tile.me", 1)[1][:400]
    assert "--owner-mine" in me_block, ".tile.me must take the mine-blue token, not gold"
    assert ".enemy-village" in css or ".tile.enemy" in css


def test_world_js_layers_color_under_texture():
    """Inline shorthand background nukes CSS texture layers; only the color may be inline."""
    js = (WEB / "js" / "world.js").read_text(encoding="utf-8")
    assert not re.search(r"style\.background\s*=", js), (
        "world.js must set style.backgroundColor (color only), not style.background "
        "(shorthand wipes the terrain texture background-image)")
    assert "style.backgroundColor" in js


def test_terrain_tiles_are_layered_svg_not_placeholders():
    """Terrain tiles must be real layered art (depth), not the old 3-shape doodles."""
    for name in ("plains", "forest", "hills", "mountains", "lake", "desert"):
        p = WEB / "assets" / "ui" / f"terrain_{name}.svg"
        src = p.read_text(encoding="utf-8")
        assert "<defs>" in src, f"{p.name}: expected gradient defs (depth/material)"
        shapes = len(re.findall(r"<(path|polygon|circle|ellipse|rect)\b", src))
        assert shapes >= 8, f"{p.name}: only {shapes} shapes — placeholder-level art"
