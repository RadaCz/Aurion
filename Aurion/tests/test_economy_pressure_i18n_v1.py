"""economy_pressure_v1 emitted hardcoded Czech text with no i18n key at all.

game/mvp/economy_pressure_v1.py's `summary` field for all 4 message kinds
(storage_near_cap, no_production, food_limits_army, no_barracks) was a
pre-formatted Czech sentence, sent straight to the client and rendered
verbatim (aurion_web/js/village.js: `escHtml(top.summary)` — no key
resolution at all). This bypassed the i18n system entirely, unlike the
Track B precedent (scout report, player feed, tutorial quests — see
.agents/fable/STATE.md) which established the summary_key + summary_params
+ English-fallback-in-`summary` pattern for exactly this kind of backend
message. economy_pressure was missed by that sweep.

Found live: a fresh English-default guest session showed the mixed-language
sentence "...⚑ Threat: Ironfang Marauders...💡Bez kasáren trénuješ jen
milici — postav Barracks..." on the village screen — English UI chrome
with a raw Czech sentence embedded, on the P0 "why build next" banner
shown on every village view.

Fix: economy_pressure_v1 now emits summary_key + summary_params for all
4 kinds, and `summary` itself is now the English fallback text (matching
Track B's stated method: "English kept as fallback field everywhere").
The frontend already has a generic resolver (reports.js `feedSummaryText`)
for exactly this key+params+fallback contract — reused as-is, no new
frontend logic needed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from game.mvp.economy_pressure_v1 import compute_economy_pressure

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _no_cz_diacritics(s: str) -> bool:
    return not any(ch in s for ch in "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ")


def test_storage_near_cap_has_key_and_english_fallback():
    v = {"resources": {"wood": 1450, "clay": 100, "iron": 100, "food": 100},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 15, "clay": 15, "iron": 15, "food": 15},
         "buildings": {"farm": 1, "barracks": 1}}
    items = compute_economy_pressure(v)
    it = next(x for x in items if x["kind"] == "storage_near_cap")
    assert it.get("summary_key"), "storage_near_cap missing summary_key"
    assert isinstance(it.get("summary_params"), dict)
    assert it["summary_params"].get("amt") == 1450
    assert it["summary_params"].get("cap") == 1500
    assert _no_cz_diacritics(it["summary"]), f"summary must be English fallback: {it['summary']!r}"


def test_no_production_has_key_and_english_fallback():
    v = {"resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 0, "clay": 15, "iron": 15, "food": 15},
         "buildings": {"farm": 1, "barracks": 1}}
    items = compute_economy_pressure(v)
    wood = next(it for it in items if it["kind"] == "no_production" and it["recommend"] == "lumberyard")
    assert wood.get("summary_key"), "no_production missing summary_key"
    assert "wood" in wood["summary_key"].lower()
    assert _no_cz_diacritics(wood["summary"]), f"summary must be English fallback: {wood['summary']!r}"


def test_food_limits_army_has_key_and_english_fallback():
    v = {"resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 15, "clay": 15, "iron": 15, "food": 0},
         "buildings": {"farm": 0, "crop_field": 0, "barracks": 1}}
    items = compute_economy_pressure(v)
    it = next(x for x in items if x["kind"] == "food_limits_army")
    assert it.get("summary_key") == "economy.foodLimitsArmy"
    assert _no_cz_diacritics(it["summary"]), f"summary must be English fallback: {it['summary']!r}"


def test_no_barracks_has_key_and_english_fallback():
    v = {"resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 15, "clay": 15, "iron": 15, "food": 15},
         "buildings": {"farm": 1, "barracks": 0}}
    items = compute_economy_pressure(v)
    it = next(x for x in items if x["kind"] == "no_barracks")
    assert it.get("summary_key") == "economy.noBarracks"
    assert _no_cz_diacritics(it["summary"]), f"summary must be English fallback: {it['summary']!r}"


def test_all_emitted_summary_keys_exist_in_both_locales():
    v = {"resources": {"wood": 1450, "clay": 50, "iron": 50, "food": 50},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
         "buildings": {"farm": 0, "crop_field": 0, "barracks": 0}}
    items = compute_economy_pressure(v)
    keys = {it["summary_key"] for it in items if it.get("summary_key")}
    assert keys, "no summary_key emitted at all"
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in keys:
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_frontend_reads_summary_key_via_feed_summary_text():
    src = _read("js/village.js")
    # regression guard: village.js must resolve economy_pressure items through
    # feedSummaryText (key+params+fallback), not use item.summary raw.
    assert "feedSummaryText(" in src, (
        "village.js should render economy_pressure summaries through "
        "feedSummaryText() so summary_key/summary_params are honored, "
        "not read item.summary directly (which is now just the English fallback)"
    )
