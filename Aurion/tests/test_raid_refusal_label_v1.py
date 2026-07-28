"""A raid on an empty tile must refuse with an actionable label, not a raw code.

The quick/raid endpoint refuses a tile with no defender by sending the machine
code `no_village_at_coords` (quick_actions_route.py / service.py). apiPost maps a
refusal code to `reject.<code>` player copy when that key exists, else it leaks
the raw code or the bare English explanation ("No village found at specified
coordinates") — a dead-end message with no next step. This guard keeps the
client label present in both locales so the leak can't return. Static contract.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

# The refusal code the raid endpoints actually emit for an empty tile.
RAID_EMPTY_TILE_CODE = "no_village_at_coords"


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_server_still_emits_the_code():
    """If the endpoint stops sending this code, this guard's premise is stale."""
    src = _read("clients/game_api/quick_actions_route.py")
    assert RAID_EMPTY_TILE_CODE in src, "quick/raid no longer emits no_village_at_coords — revisit this guard"


def test_client_has_actionable_label_in_both_locales():
    key = f'"reject.{RAID_EMPTY_TILE_CODE}"'
    for locale in ("i18n/en.js", "i18n/cs.js"):
        src = (WEB / locale).read_text(encoding="utf-8")
        assert key in src, f"{locale} missing {key} — the raw refusal code/sentence would leak to the raid toast"


def test_english_refusal_sentence_is_mapped_in_client():
    """Stale English detail must not bypass i18n (api.js ENGLISH_TO_CODE)."""
    api = (WEB / "js" / "api.js").read_text(encoding="utf-8")
    assert "No village found at specified coordinates" in api
    assert RAID_EMPTY_TILE_CODE in api


def test_raid_intercept_routes_dungeon_away_from_quick_raid():
    combat = (WEB / "js" / "combat.js").read_text(encoding="utf-8")
    assert "openDungeonRaidModal" in combat
    assert "isDungeonTile" in combat
    # The dungeon branch must sit inside interceptRaidFlowAction.
    i = combat.find("function interceptRaidFlowAction")
    assert i >= 0
    chunk = combat[i : i + 900]
    assert "openDungeonRaidModal" in chunk
    assert "quick/raid" in chunk
