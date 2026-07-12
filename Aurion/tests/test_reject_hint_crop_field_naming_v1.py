"""Reject hints must say "Crop Field", never "Farm" (locked identity, v710).

test_crop_field_identity_v1.py locked the one-food-building identity:
Crop Field (EN) / Pole (CS), never "Farm" in player copy — and en.js's
reject.food_deficit correctly says "build a Crop Field". But two backend
sources of the SAME player-facing hint still said "build a Farm":

  - game/mvp/player_feed_v1.py _REJECT_EN (food_deficit, insufficient_food)
    -> rendered verbatim into the Reports feed as
    "COMMAND_REJECTED ... rejected: not enough food — build a Farm"
  - clients/game_api/quick_preflight.py food_deficit detail
    -> returned as reason_text/detail in the 400 body (surfaces in dev
    tools and any client that shows the raw detail)

Found live during the first-15-min sweep: a real quick/train 400 carried
"village is in food deficit — build a Farm" while the village screen
next to it says "Crop Field #1". A new player sees two names for one
building — exactly the confusion the identity decision closed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_player_feed_reject_fallbacks_use_crop_field():
    src = _read("game/mvp/player_feed_v1.py")
    assert "build a Farm" not in src, (
        'player_feed_v1.py reject fallbacks must say "build a Crop Field" '
        '— "Farm" in player copy violates the locked crop-field identity'
    )
    assert "build a Crop Field" in src


def test_quick_preflight_food_deficit_detail_uses_crop_field():
    src = _read("clients/game_api/quick_preflight.py")
    assert "build a Farm" not in src, (
        'quick_preflight.py food_deficit detail must say "build a Crop '
        'Field" — "Farm" in player copy violates the locked identity'
    )
    assert "build a Crop Field" in src


def test_rendered_feed_reject_summary_says_crop_field():
    # Runtime proof: the actual player-facing summary string the feed
    # builder produces for a hint-less food_deficit rejection.
    from game.mvp.player_feed_v1 import build_player_feed

    events = [{
        "type": "COMMAND_REJECTED",
        "execute_tick": 5,
        "id": "event_test_1",
        "payload": {"player_id": "p1", "command_type": "TRAIN", "reason": "food_deficit"},
    }]
    feed = build_player_feed(
        events=events, reports_recent=[], player_id="p1", owned_village_ids=[],
    )
    rejected = [it for it in feed if it.get("kind") == "COMMAND_REJECTED"]
    assert rejected, f"expected a COMMAND_REJECTED feed item, got {feed}"
    summary = str(rejected[0].get("summary") or "")
    assert "Crop Field" in summary and "Farm" not in summary, (
        f"player-facing reject summary must use the locked Crop Field "
        f"name, got: {summary!r}"
    )
