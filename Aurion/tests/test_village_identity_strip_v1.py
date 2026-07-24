"""Fáze 1 — village identity strip (#34/#35): my fortress, at a glance.

Top of the village scene answers: who am I (handle + faction), where (coords),
how many (population from villagers.total), what do I make (production/tick,
reusing the existing res-ic SVG icon classes — no new emoji), what am I doing
(current flow goal) and who threatens me (named deck threat). All values come
from status; nothing invented (a village NAME does not exist as a concept, so
none is shown).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_identity_strip_renders_real_fields():
    js = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    assert "village-identity" in js, "identity strip testid missing"
    assert "villagers" in js and ".total" in js, "population must come from villagers.total"
    assert "threat_name" in js, "named threat comes from the target deck, not invented"
    assert "res-ic" in js, "production line reuses the existing SVG res-ic classes (no emoji)"
    strip_src = js.split("function renderVillageIdentityStrip", 1)[1]
    strip_src = strip_src.split("function renderVillageCommandBar", 1)[0]
    assert 'onclick="' not in strip_src, "no inline onclick in new code"


def test_identity_i18n_en_ssot_plus_cs():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    for key in ('"village.identity.population"', '"village.identity.focus"',
                '"village.identity.threat"',
                # #4a: persistent threat-level chip copy
                '"village.identity.threatLevel.wary"', '"village.identity.threatLevel.danger"'):
        assert key in en, f"{key} missing in en.js (SSOT)"
        assert key in cs, f"{key} missing in cs.js (mirror)"


def test_material_css_covers_identity_strip():
    css = (WEB / "aurion-material.css").read_text(encoding="utf-8")
    assert ".village-identity" in css
    # #4a: threat-level chip variants are styled (wary amber / danger red)
    assert ".vi-threat-wary" in css and ".vi-threat-danger" in css


def test_threat_level_chip_reads_status_threat():
    """#4a: the identity strip surfaces status.threat.level as a persistent chip so the defense beat
    is visible BEFORE a strike schedules (not only during the retaliation's warning window)."""
    js = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    assert "s.threat" in js and "village-identity-threat-level" in js, \
        "identity strip must render a threat-level chip from status.threat"
    strip_src = js.split("function renderVillageIdentityStrip", 1)[1].split("\nfunction ", 1)[0]
    assert 'onclick="' not in strip_src, "no inline onclick in new code"
    # CALM must stay quiet (chip only for WARY/DANGER) so the strip isn't noisy on a peaceful village.
    assert '"WARY"' in strip_src and '"DANGER"' in strip_src, \
        "chip is gated to WARY/DANGER; CALM shows nothing"
