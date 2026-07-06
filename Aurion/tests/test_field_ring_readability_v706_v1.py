"""Field ring shows level/production; worker % on hover only."""

from __future__ import annotations

from pathlib import Path

VILLAGE = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "village.js").read_text(encoding="utf-8")
CSS = (Path(__file__).resolve().parents[1] / "aurion_web" / "aurion-shell.css").read_text(encoding="utf-8")


def test_field_lv_badge_always_visible():
    assert 'built?("L"+lv):"+"' in VILLAGE


def test_field_slot_shows_prod_in_label():
    assert "/tick" in VILLAGE
    assert "slotLabel" in VILLAGE


def test_worker_hint_hidden_until_hover():
    assert "field-worker-hint" in CSS
    assert "opacity:0" in CSS
