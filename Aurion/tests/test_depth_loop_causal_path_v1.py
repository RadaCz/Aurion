"""D1.1/D1.2 causal proof: expedition -> dungeon key -> keyed dungeon -> HERO_GEAR.

Drives tools/depth_loop_causal_gate_v1.run_causal_gate. Production commands only:
no troop injection, no reward seeding, no stat edits (world_config/ux_config ops
flags are the only fixtures). Two loops are proven and must BOTH hold:

  - t1_*: the intended onboarding loop (first expedition -> onboarding
    key/dungeon_t1 -> keyed tier-1 dungeon -> deterministic first gear),
  - t3_*: the deeper loop (ruins_07 key table -> tier-3 cave -> second gear).

The squad-gear Gear Law rejection fixture intentionally lives elsewhere
(tests/test_salvage_inventory_json_squad_reject_v1.py + the authority gate).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.depth_loop_causal_gate_v1 import run_causal_gate, CausalFailure


@pytest.mark.slow_io
@pytest.mark.xdist_group(name="heavy_io")
def test_depth_loop_causal_path_v1(tmp_path: Path) -> None:
    try:
        result = run_causal_gate(tmp_path, seed=1)
    except CausalFailure as e:
        pytest.fail(f"DEPTH_LOOP_CAUSAL_FAIL blocker={e.blocker} detail={e.detail}")

    assert result["verdict"] == "DEPTH_LOOP_CAUSAL_PASS"
    required = {
        # intended onboarding T1 loop
        "t1_rejected_keyless_raid_consumes_nothing",
        "t1_first_expedition_grants_onboarding_key_exactly_once",
        "t1_tutorial_grants_t2_key_with_matching_map_target",
        "t1_insufficient_troop_raid_leaves_key_and_run_unchanged",
        "t1_key_consumed_exactly_once_and_first_clear_mints_deterministic_gear",
        "t1_duplicate_raid_after_clear_duplicates_nothing",
        "t1_gear_reaches_equip_and_salvage_authority_exactly_once",
        "t2_insufficient_troop_raid_leaves_key_and_run_unchanged",
        "t2_key_consumed_exactly_once_and_first_clear_mints_deterministic_gear",
        # deeper T3 loop (secondary evidence, never a silent fallback)
        "t3_expedition_deterministically_earns_required_key",
        "t3_key_consumed_exactly_once_and_first_clear_mints_deterministic_gear",
    }
    assert required.issubset(set(result["checks"])), sorted(required - set(result["checks"]))

    ev = result["evidence"]
    # T1 key chain: onboarding grant identity equals the tier-1 requirement.
    assert ev["t1_key_grant"]["item"] == "key/dungeon_t1"
    assert ev["t1_target_dungeon"]["required_key"] == "key/dungeon_t1"
    assert ev["t1_target_dungeon"]["tier"] == 1
    # Exactly-once CONSUMPTION per clear. The key economy is multi-source (onboarding step + expedition
    # drops + objective rewards), so the ABSOLUTE count after opening a run is not zero — the invariant
    # that matters is the DELTA: opening the run spends exactly one key at creation (key_before - 1), and
    # every subsequent room raid leaves the count there, never consuming again.
    for loop in ("t1_keyed_clear", "t2_keyed_clear", "t3_keyed_clear"):
        counts = ev[loop]["key_counts"]
        key_after = ev[loop]["key_after"]
        assert key_after == ev[loop]["key_before"] - 1, (loop, ev[loop]["key_before"], key_after)
        assert counts and all(k == key_after for k in counts), (loop, counts, key_after)
    # First-clear gear identities match the precomputed production seed contract.
    for loop in ("t1_first_clear_gear", "t2_first_clear_gear", "t3_first_clear_gear"):
        assert ev[loop]["identity_matches_precomputed_contract"] is True
    assert ev["t1_first_clear_gear"]["key"] == ev["expected_first_clear_gear"]["t1"]["key"]
    assert ev["t2_first_clear_gear"]["key"] == ev["expected_first_clear_gear"]["t2"]["key"]
    assert ev["t3_first_clear_gear"]["key"] == ev["expected_first_clear_gear"]["t3"]["key"]
    assert ev["t3_first_clear_gear"]["key"] == "helmet_epic"
    assert ev["t2_key_grant"]["item"] == "key/dungeon_t2"
    assert ev["t2_target_dungeon"]["tier"] == 2
    # Production squad path (TRAIN only) and a plausible onboarding cost.
    assert ev["t1_keyed_clear"]["squad"] >= 45
    assert ev["t1_cost_to_first_gear"]["expeditions"] == 1
    assert ev["t1_cost_to_first_gear"]["commands"] <= 40
    assert result["production_defects"] == []
