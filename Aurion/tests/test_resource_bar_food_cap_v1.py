"""Village Depth Wave 1, Task 3 (owner-approved 2026-07-12): the resource
bar must show the FOOD cap separately from the shared Warehouse cap -- a
Granary raises food storage only, so the food pill's /cap, storage bar and
fill-ETA must read building_effects.food_cap, not the shared resource_cap
that still governs wood/clay/iron.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _render_top() -> str:
    return _read("js/coach.js").split("function renderTop")[1]


def test_food_cap_read_from_building_effects():
    top = _render_top()
    assert "food_cap" in top, "renderTop must read building_effects.food_cap"


def test_food_resource_uses_its_own_cap_not_shared_resource_cap():
    top = _render_top()
    # The per-resource cap must branch on the food key -- proves the food
    # pill/ETA/storage-bar do not fall back to the shared warehouse cap.
    assert re.search(r'r\.k\s*===\s*"food"\s*\?\s*foodCap\s*:\s*cap', top), (
        "each resource row must pick foodCap for food and cap (warehouse) "
        "for wood/clay/iron"
    )


def test_building_effects_food_cap_backend_field():
    src = (ROOT / "game" / "mvp" / "status_cli.py").read_text(encoding="utf-8")
    assert 'effects["food_cap"]' in src
