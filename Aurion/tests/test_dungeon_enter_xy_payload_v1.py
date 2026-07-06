"""D4 — DUNGEON_ENTER x/y payload regression (hotfix 598).

Validates that the x/y surface format introduced in the 598 hotfix is accepted
by validate_payload, and that the old back-compat dungeon_id/hero_id path still
works.
"""
from __future__ import annotations

import pytest

from game.mvp.commands import validate_payload


@pytest.mark.parametrize(
    "payload,expected",
    [
        # new MVP surface: x/y coords only
        ({"x": 5, "y": 3}, None),
        ({"x": 0, "y": 0}, None),
        # back-compat: dungeon_id + hero_id
        ({"dungeon_id": "d_001", "hero_id": "h_001"}, None),
        # missing both → validation falls through to required_payload_keys check
        ({}, "missing_hero_id"),
        ({"x": 5}, "missing_hero_id"),  # only x, no y → falls through
    ],
)
def test_dungeon_enter_payload_validation(payload: dict, expected: object) -> None:
    result = validate_payload("DUNGEON_ENTER", payload)
    assert result == expected, f"payload={payload!r}: got {result!r}, want {expected!r}"
