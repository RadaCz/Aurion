"""D3 vertical slice: villager -> squad gear -> unit -> battle -> report loop.

Drives tools/d3_squad_gear_gate_v1.run_gate on a fresh deterministic world.
Production commands only (REGISTER starter kit, TRAIN, VILLAGE_BUILD_START
workshop, CRAFT_UNIT_GEAR, EQUIP_VILLAGERS, DUNGEON_RAID); no injection of
troops, gear, shards, reports or dungeon state.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.d3_squad_gear_gate_v1 import run_gate, GateFailure


@pytest.mark.slow_io
@pytest.mark.xdist_group(name="heavy_io")
def test_d3_squad_gear_vertical_slice_v1(tmp_path: Path) -> None:
    try:
        result = run_gate(tmp_path, seed=1)
    except GateFailure as e:
        pytest.fail(f"D3_SQUAD_GEAR_FAIL blocker={e.blocker} detail={e.detail}")

    assert result["verdict"] == "D3_SQUAD_GEAR_PASS"
    required = {
        "register_grants_starter_squad_gear",
        "villagers_trained",
        "workshop_built",
        "craft_unit_gear_exactly_once",
        "equip_villagers_exactly_once",
        "projection_reports_exact_squad_power",
        "battle_consumes_authoritative_squad_and_reports_gear_contribution",
        "losses_persist_and_duplicates_do_nothing",
    }
    assert required.issubset(set(result["checks"])), sorted(required - set(result["checks"]))

    ev = result["evidence"]
    # Preview and the real battle used one shared truth.
    assert ev["preview_snapshot"]["gear_delta"] == ev["battle_snapshot"]["gear_delta"]
    assert ev["preview_snapshot"]["attack"] == ev["battle_snapshot"]["final"]["attack"]
    # Gear identities are explicit and exactly-once held everywhere.
    assert ev["gear_identities"] == {"item": "unitgear/spear_t1", "before": 5, "after_craft": 7}
    assert ev["exactly_once"] == {"craft": True, "equip": True, "raid": True}
    assert ev["squad_composition"].get("spear_t1") == 7
