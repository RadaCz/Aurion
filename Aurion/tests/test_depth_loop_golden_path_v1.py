"""D1 golden path: canonical expedition -> loot -> hero gear equip/salvage loop.

Drives tools/depth_loop_gate_v1.run_gate on a fresh deterministic workdir and
asserts the authority evidence. Uses only production commands + tick processing
(plus the shared squad-state / squad-reject fixture contracts already used by
tools/demo_new_player_60s.py and tests/test_salvage_inventory_json_squad_reject_v1.py).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.depth_loop_gate_v1 import run_gate, GateFailure


@pytest.mark.slow_io
@pytest.mark.xdist_group(name="heavy_io")
def test_depth_loop_golden_path_v1(tmp_path: Path) -> None:
    try:
        result = run_gate(tmp_path, seed=1)
    except GateFailure as e:
        pytest.fail(f"DEPTH_LOOP_AUTHORITY_FAIL missing_bridge={e.code} detail={e.detail}")

    assert result["verdict"] == "DEPTH_LOOP_AUTHORITY_PASS"
    checks = set(result["checks"])
    required = {
        "expedition_resolves_and_claims_exactly_once",
        "expedition_duplicates_and_restart_do_not_remint",
        "expedition_play_increases_authoritative_hero_stat",
        "expedition_reward_identity_deterministic",
        "expedition_reward_chain_is_resources_books_keys_no_hero_gear",
        "dungeon_clear_mints_hero_gear_to_correct_owner",
        "equip_changes_authoritative_status_projection",
        "duplicate_equip_does_not_duplicate_value",
        "salvaging_equipped_gear_rejected",
        "salvaging_another_players_gear_rejected",
        "eligible_salvage_burns_once_and_mints_expected_shards_once",
        "duplicate_salvage_does_not_duplicate_value",
        "squad_gear_salvage_remains_forbidden",
    }
    assert required.issubset(checks), sorted(required - checks)

    ev = result["evidence"]
    # D1D value delta: expedition play levels the hero and raises str (feeds
    # expedition roll checks -> success preview improves).
    lvl_before, lvl_after = ev["hero_value_delta"]["level"]
    str_before, str_after = ev["hero_value_delta"]["str"]
    assert lvl_after > lvl_before
    assert str_after > str_before

    # Canonical expedition loot identity (deterministic for seed=1).
    assert ev["expedition_drops_cycle1"].get("book/basic", 0) >= 1

    # HERO_GEAR identity and equip projection delta.
    gear = ev["hero_gear"]
    assert gear["slot"] in ("head", "body", "weapon")
    assert gear["rarity"]
    assert ev["equip_projection_delta"]["after"] == {gear["slot"]: gear["item_id"]}

    # Salvage minted the Gear Law token exactly once.
    assert ev["salvage"]["token"]
    assert ev["salvage"]["yield"] >= 1
