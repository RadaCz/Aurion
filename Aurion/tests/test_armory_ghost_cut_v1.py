"""Armory ghost-building CUT guard (2026-07-13 Round 3, Track A3).

Owner Round 3: "armory je v katalogu s prázdnými effects = budova-duch".
CEO delegation: rozhodni + zapiš. Decision: CUT — armory had `effects: {}`
in `buildings_v1.json`, never rendered in the village layout (not in
`store.js` BUILDINGS list), and its only role was a phantom catalog entry.
CRAFT_UNIT_GEAR remains gated on `workshop >= 1` (see tick_runner:5470);
the "arm villagers" CTA already lives in the workshop building inspector
(village.js `armCta`) and opens the Army gear drawer.

This test guards the CUT so a future edit that resurrects armory as a
ghost trips the guard, forcing a real decision (wire real effects OR
keep it cut).
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_CATALOG = ROOT / "game" / "content" / "villages" / "buildings_v1.json"


def _catalog() -> dict:
    return json.loads(_CATALOG.read_text(encoding="utf-8"))


def test_armory_cut_from_catalog_v1() -> None:
    doc = _catalog()
    buildings = doc.get("buildings") or {}
    assert "armory" not in buildings, (
        "armory was cut in Round 3 (see DECISIONS.md 'Armory building — CUT'). "
        "If you want to re-introduce it, ship real engine effects in the same "
        "commit and remove this guard along with the DECISIONS.md entry."
    )


def test_workshop_stays_present_v1() -> None:
    """The craft home stays: workshop is the entry point CRAFT_UNIT_GEAR gates on."""
    buildings = _catalog().get("buildings") or {}
    assert "workshop" in buildings, "workshop must stay — it's the craft home"


def test_forge_stays_present_v1() -> None:
    """Forge stays for future gear-craft attach; keep the prereq shape."""
    buildings = _catalog().get("buildings") or {}
    assert "forge" in buildings, "forge stays present in the catalog"
