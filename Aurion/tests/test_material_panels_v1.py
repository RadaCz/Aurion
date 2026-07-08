"""Fáze 1 — material skin on systemic surfaces (#37/#12).

One material language everywhere: panels, hub cards, research rows, army
cards and report items take the parchment+wood treatment from the same token
set as the map reference. Gold remains reserved: the default .btn goes
parchment/wood, only .btn.gold keeps the primary-CTA gold.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "aurion_web" / "aurion-material.css")


def test_systemic_surfaces_take_material():
    css = CSS.read_text(encoding="utf-8")
    for sel in (".panel", ".research-tree-row", ".army-card", ".reportitem",
                ".report-result-card", ".game-modal"):
        assert sel in css, f"material layer must cover {sel}"


def test_secondary_buttons_parchment_gold_stays_primary():
    css = CSS.read_text(encoding="utf-8")
    assert ".btn:not(.gold)" in css, "secondary buttons take parchment/wood"
    gold_restyle = [ln for ln in css.splitlines()
                    if ".btn.gold" in ln and "{" in ln and ":not" not in ln]
    assert not gold_restyle, "never restyle .btn.gold — gold is the reserved primary CTA"
