"""Field ring shows level/production; worker % on hover only."""

from __future__ import annotations

from pathlib import Path

VILLAGE = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "village.js").read_text(encoding="utf-8")
CSS = (Path(__file__).resolve().parents[1] / "aurion_web" / "aurion-shell.css").read_text(encoding="utf-8")


def test_field_lv_badge_always_visible():
    assert 'built?("L"+lv):"+"' in VILLAGE


def test_field_slot_shows_prod_in_label():
    # GPR Commit B: the permanent per-parcel label was retired to stop the village
    # reading as 18 debug labels. Name/production/cost now live in a hover/selected
    # tip (parcel-tip); the level badge stays always-on. Info is not lost, only moved.
    assert "/tick" in VILLAGE
    assert "parcel-tip" in VILLAGE
    assert "fieldProdTooltip" in VILLAGE


def test_worker_hint_hidden_until_hover():
    assert "field-worker-hint" in CSS
    assert "opacity:0" in CSS
