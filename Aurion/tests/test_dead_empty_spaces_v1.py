"""P4 dead empty spaces (owner directive 2026-07-12, from screenshots):

1. Expedition hall had a purely decorative 72px dark banner
   (.expedition-hall-art) above the real content -- removed, no
   replacement needed (the compass identity already lives in the nav
   tab icon one level up).
2. The three hero gear slots (head/body/weapon) rendered as full
   army-card cards even when ALL THREE were empty (the common fresh-
   player state), each with icon+name+padding -- enough vertical space
   to bury the Squad Workshop below it. When nothing is equipped yet,
   render one compact chip row instead; the moment any slot IS
   equipped, the full per-slot cards (with stats/unequip) return.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_expedition_hall_art_banner_removed():
    src = _read("js/expedition.js")
    assert "expedition-hall-art" not in src, (
        "the purely decorative empty banner must be removed from the "
        "expedition hall, not just restyled"
    )


def test_gear_slots_compact_when_all_empty():
    src = _read("js/gear_panel.js")
    assert "gear-slots-compact" in src, (
        "when no gear is equipped, the three hero gear slots must render "
        "as one compact row, not three full army-card cards burying the "
        "workshop below"
    )


def test_gear_slots_full_cards_return_once_something_equipped():
    src = _read("js/gear_panel.js")
    # The original full-card path (gearSlotCardEl over GEAR_SLOTS) must
    # still exist -- compact mode only replaces the ALL-empty case.
    assert "gearSlotCardEl(sd, equippedBySlot)" in src
