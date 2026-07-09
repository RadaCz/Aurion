"""Fáze 2 — unit accounting (#31/#51): available / away / training.

Available (village.troops) and training (queues.train) were already shown.
Away was missing — this adds it, summed from real active-travel troop
payloads, excluding hostile (incoming enemy) travels via the existing
isHostileTravel filter.

Step 0 finding: the engine has NO "wounded" state (battle resolution only
produces survivors/losses) and NO per-unit upkeep/crop field. Both stay
unbuilt here rather than fabricated — this test guards that the new code
doesn't invent one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_away_counts_helper_filters_hostile_travels():
    js = (WEB / "js" / "army.js").read_text(encoding="utf-8")
    assert "function armyAwayCounts" in js
    fn_src = js.split("function armyAwayCounts", 1)[1].split("function collectUnitgearCounts", 1)[0]
    assert "isHostileTravel" in fn_src, "away accounting must exclude incoming enemy travels"
    assert "activeTravels" in fn_src


def test_no_fabricated_wounded_or_upkeep_state():
    js = (WEB / "js" / "army.js").read_text(encoding="utf-8")
    fn_src = js.split("function armyAwayCounts", 1)[1].split("function collectUnitgearCounts", 1)[0]
    assert "wounded" not in fn_src.lower()
    assert "upkeep" not in fn_src.lower()


def test_away_badge_rendered_per_unit_card():
    js = (WEB / "js" / "army.js").read_text(encoding="utf-8")
    assert 'data-testid="army-away-' in js
    assert '"army.awayCount"' in js


def test_i18n_en_ssot_plus_cs():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    assert '"army.awayCount"' in en, "army.awayCount missing in en.js (SSOT)"
    assert '"army.awayCount"' in cs, "army.awayCount missing in cs.js (mirror)"
