"""Two i18n keys referenced by the UI were missing from both en.js and cs.js.

t(key) in aurion_web/js/i18n.js falls back to the raw key string when a key
isn't in PACK (see i18n.js:8-9: `if(s == null) s = String(key || "")`), so a
missing key means the player literally sees "combat.replayUnavailable" or
"research.inProgress" instead of real text.

- js/dungeon_hub.js:136 toasts t("combat.replayUnavailable") when a replay
  viewer isn't available.
- js/research.js:161 shows t("research.inProgress") as the active-research
  queue chip — visible on every playthrough that reaches the research step.

Static source + i18n contract only.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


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
