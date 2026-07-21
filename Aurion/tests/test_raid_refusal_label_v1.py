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
