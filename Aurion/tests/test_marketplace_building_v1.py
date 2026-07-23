"""Village Depth Wave 1, Task 4 (owner-approved 2026-07-12): Marketplace
joins the real building catalog, the interior scene ring, and gets its own
art. v711 explicitly removed "market" as a phantom building the canonical
catalog never knew ("the Market feature/NPC trader keeps its modal; only
the fake building identity is gone" -- store.js:62-64). This task resolves
that historical phantom-removal correctly: market becomes a REAL building
with a real catalog/cost/slot, not a fake identity layered on a free
feature. The trade-gate wiring itself (Task 5) is a separate commit,
pending live verification of _assert_market_not_disabled's scope.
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


def test_market_in_canonical_catalog():
    doc = json.loads((ROOT / "game" / "content" / "villages" / "buildings_v1.json").read_text(encoding="utf-8"))
    bs = doc["buildings"]
    assert "market" in bs, "market must join the single canonical building catalog"
    m = bs["market"]
    assert m["max_level"] == 20
    assert m["prereq"] == {}, "market is a basic economy building, buildable from tick 0"


def test_market_has_a_real_cost_curve():
    from game.mvp.economy_costs import build_cost
    c1 = build_cost("market", 1)
    assert c1 == {"wood": 40, "clay": 40, "iron": 40, "food": 16}, (  # 2026-07-23: entry costs scaled x8
        "must use the pre-existing market cost curve in economy_costs.py"
    )


def test_market_in_live_interior_scene_ring():
    src = _read("js/village.js")
    ring_line = next(l for l in src.splitlines() if l.strip().startswith("const INTERIOR_RING"))
    assert "market" in ring_line


def test_market_has_metadata_and_art():
    store = _read("js/store.js")
    assert "market:" in store, "BLD metadata entry missing for market"
    village = _read("js/village.js")
    assert "market:`<svg" in village.replace(" ", ""), (
        "market needs its own interior building SVG"
    )


def test_market_i18n_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("building.market", "building.market.desc"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
