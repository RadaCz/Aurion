"""i18n keys referenced by the UI that were missing from both en.js and cs.js.

t(key) in aurion_web/js/i18n.js falls back to the raw key string when a key
isn't in PACK (see i18n.js:8-9: `if(s == null) s = String(key || "")`), so a
missing key means the player literally sees the internal key text instead of
real copy.

Static keys found missing (2026-07-11):
- js/dungeon_hub.js:136 toasts t("combat.replayUnavailable") when a replay
  viewer isn't available.
- js/research.js:161 shows t("research.inProgress") as the active-research
  queue chip — visible on every playthrough that reaches the research step.

Dynamic key found missing (2026-07-11): js/gear_panel.js:232/... renders
t("gear.slot." + item.slot) for every item in the player's gear stash.
item.slot comes from game/content/items/gear_v1.json, which declares 4
slots (head, body, weapon, trinket) — trinket-slot items (gear_token_t1,
scout_lens_t1) are craftable per game/content/crafting/recipes_v1.json, so
this was reachable, not dead content. "gear.slot.trinket" had no entry in
either locale.

Static source + i18n contract only.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

# The full canonical set of gear slots declared by content — cross-checked
# against i18n so a new slot added to content can't silently ship without
# a label (same failure mode "trinket" had).
CANONICAL_GEAR_SLOTS = ("head", "body", "weapon", "trinket")


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_dungeon_hub_references_combat_replay_unavailable_key():
    src = _read("js/dungeon_hub.js")
    assert 't("combat.replayUnavailable")' in src


def test_research_panel_references_in_progress_key():
    src = _read("js/research.js")
    assert 't("research.inProgress")' in src


@pytest.mark.parametrize("key", ["combat.replayUnavailable", "research.inProgress"])
def test_referenced_keys_exist_in_both_locales(key: str):
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    assert f'"{key}"' in en, f"en.js missing {key} (player would see the raw key)"
    assert f'"{key}"' in cs, f"cs.js missing {key} (player would see the raw key)"


def test_gear_v1_json_declares_exactly_the_canonical_slots():
    import json

    doc = json.loads((ROOT / "game" / "content" / "items" / "gear_v1.json").read_text(encoding="utf-8"))
    gear = doc.get("gear") if isinstance(doc, dict) else {}
    slots = {str(item.get("slot")) for item in gear.values() if isinstance(item, dict) and item.get("slot")}
    # If content adds a new slot, this fails loudly instead of silently
    # shipping an untranslated "gear.slot.<newslot>" to players.
    assert slots <= set(CANONICAL_GEAR_SLOTS), (
        f"gear_v1.json declares slot(s) not in CANONICAL_GEAR_SLOTS: {slots - set(CANONICAL_GEAR_SLOTS)} "
        "— add the new slot's i18n key (en+cs) and extend CANONICAL_GEAR_SLOTS here"
    )


@pytest.mark.parametrize("slot", CANONICAL_GEAR_SLOTS)
def test_every_canonical_gear_slot_has_a_label_in_both_locales(slot: str):
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    key = f"gear.slot.{slot}"
    assert f'"{key}"' in en, f"en.js missing {key} (player would see the raw key in their gear stash)"
    assert f'"{key}"' in cs, f"cs.js missing {key} (player would see the raw key in their gear stash)"
