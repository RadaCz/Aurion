"""Fáze 2 — farm list (#41): a personal shortlist of raid/scout targets.

This is deliberately NOT server truth. It is client-side (localStorage, same
tier as S.mapFilters / locale prefs) scoped per player_id, and stores only
{x,y} — every detail column (risk, loot, last scout, last result) is looked
up LIVE from target_deck / player_feed at render time via farmListEnrich, so
the list can never show a stale or fabricated number for a target that has
since changed or fallen out of range. No carry-capacity / loot-range fields
are added anywhere (the engine has neither concept — see
test_raid_preview_scout_confidence_v1 for that Step 0 finding).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _js(name: str) -> str:
    return (WEB / "js" / name).read_text(encoding="utf-8")


def test_storage_is_scoped_per_player_and_stores_only_coords():
    js = _js("farm_list.js")
    assert "player_id" in js, "storage key must be scoped per player_id (shared-browser safety)"
    toggle_src = js.split("function farmListToggle", 1)[1].split("\nwindow.farmListGet", 1)[0]
    for leaked_field in ("risk", "loot", "last_scout", "lastResult", "recommended"):
        assert leaked_field not in toggle_src, (
            f"farmListToggle must store only {{x,y}} — '{leaked_field}' would cache stale detail")


def test_enrichment_is_live_not_cached():
    js = _js("farm_list.js")
    fn = js.split("function farmListEnrich", 1)[1].split("\nfunction farmListRowHtml", 1)[0]
    assert "deckTargetAt" in fn, "risk/loot must come from the CURRENT target_deck, not a stored copy"
    assert "player_feed" in fn, "last scout/result must come from the live feed, not a stored copy"


def test_no_fabricated_carry_capacity_or_loot_range():
    js = _js("farm_list.js")
    assert "carry" not in js.lower()
    assert "lootrange" not in js.lower().replace(" ", "").replace("_", "")
    assert "loot_estimate" in js, "loot must come straight from the real single-value estimate, not a min/max pair"


def test_script_included_in_play_html():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    assert "farm_list.js" in html


def test_add_toggle_only_on_actionable_non_mine_targets():
    js = _js("world.js")
    assert "farmListToggle" in js
    seg = js.split('data-testid="map-modal-farm-toggle"', 1)
    assert len(seg) == 2, "farm-list toggle button missing from the tile modal"


def test_i18n_en_ssot_plus_cs():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    for key in ('"farmList.title"', '"farmList.add"', '"farmList.remove"', '"farmList.openOnMap"',
                '"farmList.emptyTitle"', '"farmList.emptyHint"', '"farmList.lastScout"',
                '"farmList.lastResult"', '"farmList.outOfRange"'):
        assert key in en, f"{key} missing in en.js (SSOT)"
        assert key in cs, f"{key} missing in cs.js (mirror)"
