"""Army battle-rating summary guards (2026-07-13 owner-directive slice).

Owner said the depth exists but reads as a form. The server already ships
`status.squad_gear.preview.power` — the exact number the raid engine sums
over the same normalized stack. It was projected but never surfaced, so a
roster full of gear read as counts alone.

Fix: show the battle-rating number as the summary headline (falls back to
the plain unit count when the preview is absent, e.g. no squad yet).
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_ARMY_JS = ROOT / "aurion_web" / "js" / "army.js"
_PLAY_CSS = ROOT / "aurion_web" / "play.css"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def test_army_summary_reads_preview_power_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    assert "S.status.squad_gear" in src, "army summary must read squad_gear from status"
    assert "preview.power" in src or 'preview.power' in src, "preview.power must be sourced from status"


def test_army_battle_rating_testid_present_v1() -> None:
    src = _ARMY_JS.read_text(encoding="utf-8")
    assert 'data-testid="army-battle-rating"' in src, "battle-rating testid missing"


def test_army_battle_rating_falls_back_when_absent_v1() -> None:
    """When preview is absent, the code must still render a count headline."""
    src = _ARMY_JS.read_text(encoding="utf-8")
    assert 'data-testid="army-total-count"' in src, "count-headline fallback testid missing"


def test_army_battle_rating_i18n_present_en_cs_v1() -> None:
    en = _EN.read_text(encoding="utf-8")
    cs = _CS.read_text(encoding="utf-8")
    for key in ("army.battleRatingLbl", "army.battleRatingGear"):
        assert key in en, f"EN i18n missing {key!r}"
        assert key in cs, f"CS i18n missing {key!r}"


def test_army_rating_gear_chip_css_defined_v1() -> None:
    css = _PLAY_CSS.read_text(encoding="utf-8")
    assert ".army-rating-gear-chip" in css, "CSS class .army-rating-gear-chip missing"


def test_army_battle_rating_uses_no_literal_labels_v1() -> None:
    """Copy for the rating headline must come from i18n, not JS literals."""
    src = _ARMY_JS.read_text(encoding="utf-8")
    # search the window around army-battle-rating testid for hard-coded English/Czech labels
    idx = src.find("army-battle-rating")
    assert idx > 0
    window = src[max(0, idx - 200): idx + 600]
    for literal in ('"battle rating"', "'battle rating'", '"bojová síla"'):
        assert literal not in window, f"literal {literal!r} near rating headline — use i18n"
