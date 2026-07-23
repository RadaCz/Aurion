"""KROK 42: Test that buildings have real effects (warehouse increases cap, wall increases defense)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary


def test_warehouse_increases_cap(tmp_path: Path):
    """Test that warehouse level increases resource cap."""
    wd = tmp_path / "workdir"
    
    # Initialize world
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    
    # Create contract.json
    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")
    
    # Register player
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 5, "y": 5}, client_request_id="test_buildings_register")
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Get village
    status = read_status_summary(str(wd), "p1")
    village_id = status.get("village_id")
    assert village_id is not None
    
    # Check initial cap (should be base cap)
    village = status.get("village", {})
    building_effects = village.get("building_effects", {})
    base_cap = building_effects.get("resource_cap", 500)
    
    # Get initial warehouse level
    buildings = village.get("buildings", {})
    initial_warehouse_lvl = int(buildings.get("warehouse", 0) or 0)

    # 2026-07-23: entry build costs were scaled up; top up so the warehouse affords (this test
    # is about the warehouse cap EFFECT, not affordability).
    _vp = wd / "villages.json"
    _vd = json.loads(_vp.read_text(encoding="utf-8"))
    _vd["villages"][village_id]["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
    _vp.write_text(json.dumps(_vd), encoding="utf-8")

    # Build warehouse level 1 (if not already built)
    target_lvl = initial_warehouse_lvl + 1
    write_command(
        str(wd),
        player_id="p1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": village_id, "building": "warehouse"},
        client_request_id="test_buildings_warehouse_l1"
    )
    
    # Run ticks until build completes
    for _ in range(15):
        result = run_tick(str(wd), contract_path=str(contract_path))
        if result.get("events_processed", 0) > 0:
            # Check if build finished
            status_check = read_status_summary(str(wd), "p1")
            village_check = status_check.get("village", {})
            buildings_check = village_check.get("buildings", {})
            if int(buildings_check.get("warehouse", 0) or 0) >= target_lvl:
                break
    
    # Check cap increased
    status = read_status_summary(str(wd), "p1")
    village = status.get("village", {})
    building_effects = village.get("building_effects", {})
    new_cap = building_effects.get("resource_cap", 500)
    expected_cap_lvl1 = base_cap + (250 * target_lvl)  # 2026-07-23: SSOT +250/warehouse
    
    assert new_cap > base_cap, f"Cap should increase from {base_cap} to {new_cap}"
    assert new_cap == expected_cap_lvl1, f"Warehouse lvl {target_lvl} should result in cap {expected_cap_lvl1} (got {new_cap})"
    
    # Build warehouse level 2
    target_lvl2 = target_lvl + 1
    expected_cap_lvl2 = base_cap + (250 * target_lvl2)  # 2026-07-23: SSOT +250/warehouse
    write_command(
        str(wd),
        player_id="p1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": village_id, "building": "warehouse"},
        client_request_id="test_buildings_warehouse_l2"
    )
    
    # Run ticks until build completes
    for _ in range(15):
        result = run_tick(str(wd), contract_path=str(contract_path))
        if result.get("events_processed", 0) > 0:
            # Check if build finished
            status_check = read_status_summary(str(wd), "p1")
            village_check = status_check.get("village", {})
            buildings_check = village_check.get("buildings", {})
            if int(buildings_check.get("warehouse", 0) or 0) >= target_lvl2:
                break
    
    # Check cap increased again
    status = read_status_summary(str(wd), "p1")
    village = status.get("village", {})
    building_effects = village.get("building_effects", {})
    final_cap = building_effects.get("resource_cap", 500)
    
    assert final_cap == expected_cap_lvl2, f"Warehouse lvl {target_lvl2} should result in cap {expected_cap_lvl2} (got {final_cap})"


def test_wall_increases_defense_in_battle(tmp_path: Path):
    """Test that wall level increases defense in battle."""
    wd = tmp_path / "workdir"
    
    # Initialize world
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    
    # Create contract.json
    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")
    
    # Register player
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 5, "y": 5}, client_request_id="test_buildings_register")
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Get villages
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    
    # Find player village and NPC village
    player_vid = None
    npc_vid = None
    for vid, v in villages.items():
        if v.get("owner_id") == "p1":
            player_vid = vid
        elif v.get("owner_id", "").startswith("npc_"):
            npc_vid = vid
    
    assert player_vid is not None, "Player village should exist"
    assert npc_vid is not None, "NPC village should exist"
    
    # Give NPC village same troops, no wall - ensure consistent state
    npc_v = villages[npc_vid]
    npc_v["troops"] = {"militia": 20, "archer": 5}
    npc_v.setdefault("buildings", {})
    npc_v["buildings"]["hq"] = 1
    npc_v["buildings"]["farm"] = 1
    # Explicitly remove wall for first attack
    if "wall" in npc_v["buildings"]:
        del npc_v["buildings"]["wall"]
    npc_v["resources"] = {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}
    
    # Give player village troops
    player_v = villages[player_vid]
    player_v["troops"] = {"militia": 30, "archer": 10}
    player_v["resources"] = {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}
    
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Attack NPC without wall - get defense
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={
            "from_village_id": player_vid,
            "to_village_id": npc_vid,
            "troops": {"militia": 20, "archer": 5}
        },
        client_request_id="test_buildings_attack_no_wall"
    )
    
    # Run ticks until battle resolves
    for _ in range(20):
        result = run_tick(str(wd), contract_path=str(contract_path))
        if result.get("events_processed", 0) > 0:
            break
    
    # Find battle report (first attack, no wall)
    reports_dir = wd / "reports"
    defense_no_wall = 0
    report_no_wall_id = None
    report_count_before = 0
    if reports_dir.exists():
        reports_before = list(reports_dir.glob("battle_*.json"))
        report_count_before = len(reports_before)
        if reports_before:
            # Get the most recent report (first attack, no wall)
            latest_report_before = max(reports_before, key=lambda p: p.stat().st_mtime)
            report_no_wall_id = latest_report_before.stem
            report_data_before = json.loads(latest_report_before.read_text(encoding="utf-8"))
            defense_no_wall = report_data_before.get("why", {}).get("defense_total", 0)
            # Also check defense_bonus_from_wall - should be 0 for no wall
            wall_bonus_before = report_data_before.get("why", {}).get("defense_bonus_from_wall", 0)
            assert wall_bonus_before == 0, f"First attack should have no wall bonus (got {wall_bonus_before})"
    
    # Build wall level 1 on NPC village - restore troops to same state
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    npc_v = villages.get(npc_vid, {})
    npc_v.setdefault("buildings", {})
    npc_v["buildings"]["wall"] = 1
    # Restore troops to same state as first attack
    npc_v["troops"] = {"militia": 20, "archer": 5}
    villages[npc_vid] = npc_v
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Attack NPC with wall - get defense
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={
            "from_village_id": player_vid,
            "to_village_id": npc_vid,
            "troops": {"militia": 20, "archer": 5}
        },
        client_request_id="test_buildings_attack_with_wall"
    )
    
    # Run ticks until battle resolves
    for _ in range(20):
        result = run_tick(str(wd), contract_path=str(contract_path))
        if result.get("events_processed", 0) > 0:
            break
    
    # Find battle report (second attack, with wall)
    defense_with_wall = 0
    wall_bonus = 0
    if reports_dir.exists():
        reports_after = list(reports_dir.glob("battle_*.json"))
        if len(reports_after) > report_count_before:
            # Get the newest report that's different from the first one (should be the second attack)
            all_reports_after = sorted(reports_after, key=lambda p: p.stat().st_mtime, reverse=True)
            for report_path in all_reports_after:
                if report_path.stem != report_no_wall_id:
                    report_data = json.loads(report_path.read_text(encoding="utf-8"))
                    defense_with_wall = report_data.get("why", {}).get("defense_total", 0)
                    wall_bonus = report_data.get("why", {}).get("defense_bonus_from_wall", 0)
                    # Found the second report - break
                    break
            # If no different report found, use the latest
            if defense_with_wall == 0 and all_reports_after:
                report_data = json.loads(all_reports_after[0].read_text(encoding="utf-8"))
                defense_with_wall = report_data.get("why", {}).get("defense_total", 0)
                wall_bonus = report_data.get("why", {}).get("defense_bonus_from_wall", 0)
    
    # Wall level 1 should add +2 defense
    # Primary check: wall_bonus should be 2 in the second report
    assert wall_bonus >= 2, f"Wall lvl 1 should add at least +2 defense bonus (got {wall_bonus})"
    
    # Verify wall was actually built on NPC village
    villages_final = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    npc_v_final = villages_final.get("villages", {}).get(npc_vid, {})
    wall_lvl_final = npc_v_final.get("buildings", {}).get("wall", 0)
    assert wall_lvl_final >= 1, f"Wall should be built on NPC village (got level {wall_lvl_final})"
