"""Prereq-graph integrity guards (2026-07-14 arch guard).

Both the building catalog and the research tree use string-referenced
prereqs. Nothing stops a slice that adds `"prereq": {"academyy": 1}`
(typo) or removes a building without pruning its dependents. This test
catches those at commit time.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_BUILDINGS = ROOT / "game" / "content" / "villages" / "buildings_v1.json"
_RESEARCH = ROOT / "game" / "config" / "research_tree_v1.json"


def _buildings() -> dict:
    return json.loads(_BUILDINGS.read_text(encoding="utf-8")).get("buildings", {})


def _research_groups() -> list:
    return json.loads(_RESEARCH.read_text(encoding="utf-8")).get("groups", [])


def test_every_building_prereq_points_at_a_real_building_v1() -> None:
    buildings = _buildings()
    ids = set(buildings.keys())
    dangling = []
    for bid, spec in buildings.items():
        prereq = (spec or {}).get("prereq") or {}
        for pk, pv in prereq.items():
            if pk not in ids:
                dangling.append(f"{bid}.prereq → unknown building {pk!r}")
            if not isinstance(pv, int) or pv < 0:
                dangling.append(f"{bid}.prereq[{pk!r}] = {pv!r} — must be non-negative int")
    assert not dangling, (
        "buildings_v1.json has prereq references to buildings that don't exist "
        "in the catalog:\n  " + "\n  ".join(dangling)
    )


def test_building_catalog_reasonable_v1() -> None:
    """Sanity — regression check against 'catalog file got truncated'."""
    buildings = _buildings()
    assert len(buildings) >= 10, (
        f"only {len(buildings)} buildings in catalog — accidental truncation?"
    )
    # The three anchor buildings any surface always needs.
    for anchor in ("hq", "warehouse", "barracks"):
        assert anchor in buildings, f"anchor building {anchor!r} missing from catalog"


def test_every_research_group_prereq_points_at_a_real_group_v1() -> None:
    groups = _research_groups()
    ids = {g.get("group_id") for g in groups if isinstance(g, dict)}
    dangling = []
    for g in groups:
        if not isinstance(g, dict):
            continue
        for pre in (g.get("prerequisites") or []):
            if pre not in ids:
                dangling.append(f"group {g.get('group_id')!r} prereq → unknown group {pre!r}")
    assert not dangling, (
        "research_tree_v1.json has prereq references to groups that don't exist:\n  "
        + "\n  ".join(dangling)
    )


def test_research_tree_reasonable_v1() -> None:
    groups = _research_groups()
    assert len(groups) >= 4, f"only {len(groups)} research groups — accidental truncation?"
