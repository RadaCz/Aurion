"""Fáze 1 — operational HUD (#44/#13/#12).

The topbar already carries the numbers (value, +prod/tick, need, storage bar);
this slice makes it operational: material readability (ink on parchment chips
on a wood bar), a home-coords pill, and resource chips that jump to the fields
view on click (the Travian reflex: see wood low -> tap wood -> build).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_resource_chip_clicks_through_to_fields():
    js = (WEB / "js" / "coach.js").read_text(encoding="utf-8")
    assert re.search(r'switchTab\(\s*"village"\s*\)', js), "res chip must switch to the village tab"
    assert re.search(r'setVillageView\(\s*"fields"\s*\)', js), "res chip must land on the FIELDS view"
    assert '"res.goFields"' in js or "'res.goFields'" in js, "click affordance needs i18n title"


def test_hud_shows_home_coords():
    js = (WEB / "js" / "coach.js").read_text(encoding="utf-8")
    assert "hud-coords" in js, "coords pill (data-testid hud-coords) missing"
    assert '"hud.coords"' in js or "'hud.coords'" in js


def test_material_skin_covers_hud():
    css = (WEB / "aurion-material.css").read_text(encoding="utf-8")
    assert ".aurion-hud" in css and "--mat-wood" in css.split(".aurion-hud", 1)[1][:600], (
        "HUD bar must take the wood material")
    assert ".res-ornate" in css, "resource chips must be re-skinned by the material layer"


def test_i18n_keys_en_ssot_plus_cs():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    for key in ('"res.goFields"', '"hud.coords"'):
        assert key in en, f"{key} missing in en.js (SSOT)"
        assert key in cs, f"{key} missing in cs.js (mirror)"
