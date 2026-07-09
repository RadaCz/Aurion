"""Fáze 2 — raid preview: scout confidence (#4/#31/#56).

Step 0 finding: target_deck entries already carry defense_estimate.confidence
("scouted" | "unscouted" | "no_data") via scout_intel_v1 — it just wasn't
surfaced in the raid-launch intel card (attackTargetIntelHtml only showed
risk/recommended troops/loot). Surfacing real data, not inventing a new field.

Two things the brief also asked for here — carry capacity and a loot RANGE —
are explicitly NOT added: grepping game/mvp confirms no carry-capacity concept
exists in the engine, and loot_estimate is a single point value, not a range.
Faking either would violate "nefejkuj čísla".
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_intel_card_surfaces_scout_confidence():
    js = (WEB / "js" / "combat.js").read_text(encoding="utf-8")
    fn = js.split("function attackTargetIntelHtml", 1)[1].split("\nfunction ", 1)[0]
    assert "defense_estimate" in fn and "confidence" in fn
    assert 'data-testid="attack-target-confidence"' in fn


def test_i18n_en_ssot_plus_cs():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    for key in ('"combat.scoutConfidence.scouted"', '"combat.scoutConfidence.unscouted"',
                '"combat.scoutConfidence.no_data"'):
        assert key in en, f"{key} missing in en.js (SSOT)"
        assert key in cs, f"{key} missing in cs.js (mirror)"
