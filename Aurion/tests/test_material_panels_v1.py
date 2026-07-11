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
    # v720 phase 3 (owner brief): the material layer now OWNS the primary CTA
    # skin — the reference orange rides the --mat-cta token. The intent this
    # guard protects is unchanged: the primary must stay visually reserved,
    # distinct from the parchment secondaries, and never parchment itself.
    css = CSS.read_text(encoding="utf-8")
    assert ".btn:not(.gold)" in css, "secondary buttons take parchment/wood"
    import re
    m = re.search(r"body\.game-play \.btn\.gold\{[^}]+\}", css)
    assert m, "the primary CTA skin lives in the material layer"
    assert "--mat-cta" in m.group(0), "primary rides the CTA token"
    assert "--mat-parchment" not in m.group(0), "primary must never look like a secondary"
