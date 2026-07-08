"""Soft-unify framing (craft fáze 4).

One coherent story: the Barracks trains base units (militia/archer/scout); the
Forge/Kovárna arms villagers into stronger role units (phalanx/ranger/assassin).
The workshop is renamed to the Forge in copy and its description reflects arming
villagers (not the old, wrong "siege engines"). Surface-only.

Static source + i18n contract (aurion_web/).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_squad_workshop_shows_the_unifying_framing():
    src = _read("js/squad_workshop.js")
    assert "squad.framing" in src, "the squad workshop must carry the Kasárna vs Kovárna framing line"
    assert "squad-ws-framing" in src


def test_workshop_renamed_to_forge_and_desc_fixed():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    # the old wrong description (siege engines) is gone; it now frames arming villagers
    assert "siege engines" not in en.split('"building.workshop.desc"')[1].split(",")[0]
    # renamed in copy (Forge / Kovárna), not the generic "Workshop"
    assert '"building.workshop": "Forge"' in en
    assert '"building.workshop": "Kovárna"' in cs


def test_framing_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    assert '"squad.framing"' in en and '"squad.framing"' in cs
