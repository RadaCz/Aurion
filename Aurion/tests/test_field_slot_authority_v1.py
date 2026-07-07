"""GFA P0: one field slot = one level = one upgrade target.

Upgrading one crop field must change exactly that slot; the aggregate
buildings[type] (economy SSOT) stays the sum of its slots.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.field_slots_v1 import (
    FIELD_RING_PATTERN, derive_field_slots, project_field_slots, slots_for_type,
)
from game.mvp.tick_runner import init_workdir, run_tick

pytestmark = [pytest.mark.product, pytest.mark.determinism]


def _owned_village(td: str, owner: str = "tg_1"):
    villages = json.loads(Path(td, "villages.json").read_text(encoding="utf-8"))
    vmap = villages["villages"]
    for k in sorted(vmap.keys()):
        if str((vmap[k] or {}).get("owner_id") or "") == owner:
            return k, vmap[k], villages
    raise AssertionError("no owned village")


def _run_until_built(td: str, vid: str, max_ticks: int = 24):
    for _ in range(max_ticks):
        run_tick(td, "")
        villages = json.loads(Path(td, "villages.json").read_text(encoding="utf-8"))
        v = villages["villages"][vid]
        active = v.get("build_active") or {}
        if not active.get("active") and not (v.get("build_queue") or []):
            return v
    raise AssertionError("build did not finish in time")


def test_derivation_is_deterministic_and_sums_to_aggregate():
    b = {"crop_field": 3, "lumberyard": 1, "clay_pit": 0, "iron_mine": 7}
    a = derive_field_slots(b)
    assert a == derive_field_slots(dict(b)), "same input must derive identically"
    for btype in ("crop_field", "lumberyard", "clay_pit", "iron_mine"):
        assert sum(a[str(i)] for i in slots_for_type(btype)) == b[btype]
    # 3 crop levels over 5 slots -> first three crop slots Lv1, not all Lv3.
    crop = [a[str(i)] for i in slots_for_type("crop_field")]
    assert crop == [1, 1, 1, 0, 0]


def test_building_one_slot_changes_only_that_slot():
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=7, season_length_ticks=60)
        seed_demo(td)
        vid, v, villages = _owned_village(td)
        v["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
        Path(td, "villages.json").write_text(json.dumps(villages, sort_keys=True) + "\n", encoding="utf-8")

        crop_slots = slots_for_type("crop_field")
        target = crop_slots[2]  # deliberately NOT the first crop slot

        res = write_command(
            td, player_id="tg_1", command_type="VILLAGE_BUILD_START",
            payload={"village_id": vid, "building": "crop_field", "slot": target},
            client_request_id="slot_build_1",
        )
        assert res.get("status") == "ok"
        v = _run_until_built(td, vid)

        slots = v.get("field_slots") or {}
        assert int(slots.get(str(target)) or 0) == 1, f"target slot not credited: {slots}"
        for i in crop_slots:
            if i != target:
                assert int(slots.get(str(i)) or 0) == 0, f"other slot changed: {i} in {slots}"
        # Aggregate (economy SSOT) equals the sum of slots.
        assert int(v["buildings"]["crop_field"]) == 1
        assert sum(int(slots.get(str(i)) or 0) for i in crop_slots) == 1

        # Second build on a DIFFERENT slot -> two distinct Lv1 slots, aggregate 2.
        res = write_command(
            td, player_id="tg_1", command_type="VILLAGE_BUILD_START",
            payload={"village_id": vid, "building": "crop_field", "slot": crop_slots[0]},
            client_request_id="slot_build_2",
        )
        assert res.get("status") == "ok"
        v = _run_until_built(td, vid)
        slots = v.get("field_slots") or {}
        assert int(slots.get(str(crop_slots[0])) or 0) == 1
        assert int(slots.get(str(target)) or 0) == 1
        assert int(v["buildings"]["crop_field"]) == 2

        # Reload from disk preserves slot identity (truth, not a UI illusion).
        v2 = json.loads(Path(td, "villages.json").read_text(encoding="utf-8"))["villages"][vid]
        assert (v2.get("field_slots") or {}) == slots


def test_build_without_slot_auto_picks_deterministically():
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=7, season_length_ticks=60)
        seed_demo(td)
        vid, v, villages = _owned_village(td)
        v["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
        Path(td, "villages.json").write_text(json.dumps(villages, sort_keys=True) + "\n", encoding="utf-8")

        res = write_command(
            td, player_id="tg_1", command_type="VILLAGE_BUILD_START",
            payload={"village_id": vid, "building": "iron_mine"},
            client_request_id="slot_auto_1",
        )
        assert res.get("status") == "ok"
        v = _run_until_built(td, vid)
        slots = v.get("field_slots") or {}
        iron = slots_for_type("iron_mine")
        # Auto-pick: lowest level, lowest index -> the FIRST iron slot.
        assert int(slots.get(str(iron[0])) or 0) == 1
        assert all(int(slots.get(str(i)) or 0) == 0 for i in iron[1:])


def test_projection_for_legacy_village_without_slot_truth():
    # A village that never stored field_slots still projects a deterministic split.
    village = {"buildings": {"crop_field": 2, "lumberyard": 4, "clay_pit": 0, "iron_mine": 1}}
    p = project_field_slots(village)
    crop = [p[str(i)] for i in slots_for_type("crop_field")]
    assert crop == [1, 1, 0, 0, 0]
    assert "field_slots" not in village, "projection must not mutate truth"


def test_ring_pattern_matches_ui_constant():
    """Server pattern is SSOT; the village.js layout constant must mirror it."""
    js = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "village.js").read_text(encoding="utf-8")
    for btype in set(FIELD_RING_PATTERN):
        needed = FIELD_RING_PATTERN.count(btype)
        # crude but honest: the JS pattern block must list the type exactly N times
        import re
        block = re.search(r"FIELD_RING_PATTERN\s*=\s*\[(.*?)\]", js, re.S)
        assert block, "FIELD_RING_PATTERN missing in village.js"
        assert block.group(1).count('"' + btype + '"') == needed
