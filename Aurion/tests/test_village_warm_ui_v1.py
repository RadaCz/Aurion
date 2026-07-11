"""v720 phase 3 — warm UI chrome on the reference palette.

The design tokens live in aurion-material.css (the last-loaded skin
layer): CTA orange, accent red, grass and plate tones join the existing
--mat-* set; the primary gold CTA becomes the reference orange; the
resource cards read as warm framed plaques (icon + value/cap + rate, not
bare numbers); and the muddy dark-green scene gradients are overridden by
the reference grass tones from the sprites. Presentation only.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _css() -> str:
    return (WEB / "aurion-material.css").read_text(encoding="utf-8")


def test_reference_tokens_defined():
    css = _css()
    for token, value in (("--mat-cta", "#e0862e"), ("--mat-accent", "#cc4433"),
                         ("--mat-grass", "#8cb84e"), ("--mat-grass-dk", "#7ea840"),
                         ("--mat-outline", "#5a4327"), ("--mat-plate", "#f0e6cc"),
                         ("--mat-plate-frame", "#c9a86b")):
        assert f"{token}:{value}" in css.replace(" ", ""), f"{token} must be {value}"


def test_primary_cta_is_reference_orange():
    css = _css()
    m = re.search(r"body\.game-play \.btn\.gold\{[^}]+\}", css)
    assert m, "the game primary CTA is skinned in the material layer"
    assert "--mat-cta" in m.group(0), "CTA rides the token, not a hardcoded hex"


def test_resource_cards_read_as_warm_plaques():
    css = _css()
    m = re.search(r"body\.game-play \.res-ornate\{[^}]+\}", css)
    assert m, "resource cards are skinned in the material layer"
    assert "--mat-plate-frame" in m.group(0) or "--mat-outline" in m.group(0), \
        "cards carry the warm frame"


def test_muddy_scene_greens_overridden():
    css = _css()
    for cls in (".landscape-grass", ".landscape-hills"):
        m = re.search(r"body\.game-play " + re.escape(cls) + r"\{[^}]+\}", css)
        assert m, f"{cls} must be re-skinned in the material layer"
        assert "--mat-grass" in m.group(0), f"{cls} rides the reference grass tokens"
    assert "#2a5828" not in _css(), "the muddiest green must not be reintroduced here"
