"""Village Depth Wave 1, Task 1 (owner-approved 2026-07-12): Granary joins
the real building catalog, the interior scene ring, and gets its own art.

Precedent already existed but was dormant: economy_costs.build_cost already
had a "granary" cost curve (wood:4,clay:4,iron:2,food:1, x1.6/level) and
tick_runner._village_food_cap already had a granary-cap formula -- both
unreachable because no catalog entry, village slot, or UI ever existed for
the building. This task closes the catalog+slot+sprite gap only (the food-
cap wiring itself is a separate task, pending the owner's cap/level number).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_granary_in_canonical_catalog():
    doc = json.loads((ROOT / "game" / "content" / "villages" / "buildings_v1.json").read_text(encoding="utf-8"))
    bs = doc["buildings"]
    assert "granary" in bs, "granary must join the single canonical building catalog"
    g = bs["granary"]
    assert g["max_level"] == 20
    assert isinstance(g.get("build_time_ticks"), int) and g["build_time_ticks"] > 0
    assert g["prereq"] == {}, "granary is a basic economy building, buildable from tick 0 like warehouse"


def test_granary_has_a_real_cost_curve():
    from game.mvp.economy_costs import build_cost
    c1 = build_cost("granary", 1)
    c2 = build_cost("granary", 2)
    assert c1 == {"wood": 32, "clay": 32, "iron": 16, "food": 8}, (  # 2026-07-23: entry costs scaled x8
        "must use the pre-existing granary cost curve in economy_costs.py, "
        "not a newly-invented one"
    )
    assert c2["wood"] > c1["wood"], "cost must scale with level"


def test_granary_in_live_interior_scene_ring():
    src = _read("js/village.js")
    ring_line = next(l for l in src.splitlines() if l.strip().startswith("const INTERIOR_RING"))
    assert "granary" in ring_line, (
        "INTERIOR_RING is the live polar-layout scene (confirmed: ISO_POS/"
        "CENTER_ORDER are dead code, never read outside their own "
        "definitions) -- granary must be added here to actually appear"
    )


def test_granary_has_metadata_and_art():
    store = _read("js/store.js")
    assert '"granary"' not in store or "granary:" in store, "BLD metadata entry missing"
    assert "granary:" in store, "BLD metadata entry missing for granary"
    village = _read("js/village.js")
    assert "granary:`<svg" in village.replace(" ", ""), (
        "granary needs its own interior building SVG, matching the "
        "warehouse/HQ/barracks isometric v720 style"
    )


def test_granary_i18n_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("building.granary", "building.granary.desc"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
