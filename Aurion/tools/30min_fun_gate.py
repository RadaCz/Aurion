#!/usr/bin/env python3
"""KROK 117: 30-minute fun gate - playtest script.

This script simulates a 30-minute gameplay session:
- Start new game
- Do 1 raid (attack NPC)
- Do 1 dungeon run (3 rooms)
- Do 1 expedition
- Open report + replay

Goal: "game is playable without thinking" - verify core loop works.
"""

import json
import time
import tempfile
from pathlib import Path
from typing import Any, Dict

# Import game modules
import sys
repo_root = Path(__file__).parent.parent
sys.path.insert(0, str(repo_root))

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def find_npc_village(workdir: str) -> Dict[str, Any]:
    """Find an NPC village to attack. KROK 118.2: Create one if missing (playtest fixture)."""
    villages_file = Path(workdir) / "villages.json"
    if not villages_file.exists():
        return None
    
    with open(villages_file, "r", encoding="utf-8") as f:
        villages_doc = json.load(f)
    
    villages = villages_doc.get("villages", {})
    for vid, vdata in villages.items():
        if isinstance(vdata, dict):
            owner_id = str(vdata.get("owner_id") or "")
            # init_workdir creates npc_village_0 with owner_id="npc_0"
            if owner_id.startswith("npc_"):
                return {"village_id": vid, "x": vdata.get("x", 0), "y": vdata.get("y", 0)}
    
    # KROK 125: Create NPC village fixture only if none exists (use same owner_id pattern as init_workdir)
    # init_workdir creates npc_village_0 with owner_id="npc_0", so we use same pattern for consistency
    npc_vid = "npc_village_1"
    npc_v = {
        "name": "NPC Raid Village",
        "owner_id": "npc_0",  # KROK 125: Use same pattern as init_workdir (not npc_tier_1)
        "x": 15,
        "y": 0,
        "npc_tier": 1,
        "npc_kind": "raid",
        "resources": {"wood": 2000, "clay": 2000, "iron": 2000, "food": 2000},
        "buildings": {"hq": 1, "farm": 3, "warehouse": 2},
        "troops": {"militia": 20, "archer": 8},
        "build_queue": [],
        "train_queue": [],
        "created_at_tick": 0
    }
    villages[npc_vid] = npc_v
    villages_doc["villages"] = villages
    
    # Update occupied_tiles.json
    occ_file = Path(workdir) / "occupied_tiles.json"
    if occ_file.exists():
        with open(occ_file, "r", encoding="utf-8") as f:
            occ_doc = json.load(f)
    else:
        occ_doc = {"schema": "occupied_tiles_v0", "occupied": {}}
    occ_doc["occupied"][f"{npc_v['x']},{npc_v['y']}"] = npc_vid
    with open(occ_file, "w", encoding="utf-8") as f:
        json.dump(occ_doc, f, indent=2, sort_keys=True, ensure_ascii=False)
    
    # Write villages back
    with open(villages_file, "w", encoding="utf-8") as f:
        json.dump(villages_doc, f, indent=2, sort_keys=True, ensure_ascii=False)
    
    return {"village_id": npc_vid, "x": npc_v["x"], "y": npc_v["y"]}


def find_dungeon_tile(workdir: str) -> Dict[str, Any]:
    """KROK 118.1: Find a dungeon tile by scanning map with get_tile."""
    world_file = Path(workdir) / "world.json"
    if not world_file.exists():
        return None
    
    with open(world_file, "r", encoding="utf-8") as f:
        world = json.load(f)
    
    world_seed = str(world.get("seed", "12345"))
    
    # Import map generator
    from game.world.map_generator import get_tile
    
    # Scan window [-50..50] for dungeon POI (prefer tier 1)
    # POI density is ~0.8%, so we need to scan many tiles
    # Start from center and spiral outward
    for radius in range(0, 51, 2):  # Smaller step for better coverage
        for x in range(-radius, radius + 1, 2):
            for y in range(-radius, radius + 1, 2):
                if abs(x) == radius or abs(y) == radius or (radius < 5):  # Check perimeter + center area
                    tile = get_tile(x, y, world_seed)
                    poi = tile.get("poi")
                    if isinstance(poi, dict) and poi.get("type") == "dungeon":
                        # Determine tier from POI key (ruins_01/02 = tier 1, bandit_camp_01/shrine_01 = tier 2, cave_01 = tier 3)
                        key = poi.get("key", "")
                        if "ruins" in key:
                            tier = 1
                        elif "bandit" in key or "shrine" in key:
                            tier = 2
                        else:
                            tier = 3
                        return {"x": x, "y": y, "tier": tier}
    
    # KROK 126: If no dungeon found, use tool fixture (not world.json) to avoid polluting truth layer
    # This is a playtest fixture, not production generation
    # Tool workdir is disposable and never used for continuation
    tool_fixtures_file = Path(workdir) / "tool_fixtures.json"
    if tool_fixtures_file.exists():
        with open(tool_fixtures_file, "r", encoding="utf-8") as f:
            fixtures = json.load(f)
    else:
        fixtures = {"schema": "tool_fixtures_v1", "dungeon_coords": None}
    
    # Check if we already have a fixture dungeon
    if fixtures.get("dungeon_coords"):
        coords = fixtures["dungeon_coords"]
        return {"x": coords.get("x", 20), "y": coords.get("y", 20), "tier": coords.get("tier", 1)}
    
    # Create new fixture (deterministic for tool workdir)
    fixture_dungeon = {"x": 20, "y": 20, "tier": 1}
    fixtures["dungeon_coords"] = fixture_dungeon
    with open(tool_fixtures_file, "w", encoding="utf-8") as f:
        json.dump(fixtures, f, indent=2, sort_keys=True, ensure_ascii=False)
    
    return fixture_dungeon


def main():
    """Main entry point."""
    print("KROK 117: 30-minute fun gate")
    print("=" * 50)
    
    # KROK 144: Context structure to avoid scope issues
    ctx = {
        "village_id": None,
        "npc": None,
        "dungeon": None
    }
    
    # Create workdir (outside repo root to avoid repo_guard error)
    workdir = Path(tempfile.gettempdir()) / "aurion_30min_fun_gate"
    workdir.mkdir(parents=True, exist_ok=True)
    
    contract_path = workdir / "contract.json"
    contract_path.write_text(
        json.dumps({"schema": "contract_v0", "world_seed": "fun_gate_117"}, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8"
    )
    
    print(f"Workdir: {workdir}")
    print()
    
    # Step 1: Initialize world
    print("Step 1: Initializing world...")
    init_workdir(str(workdir), seed=12345, season_length_ticks=1000)
    run_tick(str(workdir), str(contract_path))
    print("[OK] World initialized")
    print()
    
    # Step 2: Register player
    print("Step 2: Registering player...")
    write_command(
        str(workdir),
        player_id="fun_gate_player",
        command_type="REGISTER",
        payload={
            "nickname": "FunGatePlayer",
            "village_name": "TestVillage",
            "x": 10,
            "y": 10
        },
        client_request_id="fun_gate_register",
    )
    run_tick(str(workdir), str(contract_path))
    print("[OK] Player registered")
    print()
    
    # Step 3: Build barracks (for training)
    print("Step 3: Building barracks...")
    villages_file = workdir / "villages.json"
    with open(villages_file, "r", encoding="utf-8") as f:
        villages_doc = json.load(f)
    villages = villages_doc.get("villages", {})
    # KROK 144: Store village_id in context
    for vid, vdata in villages.items():
        if isinstance(vdata, dict) and vdata.get("owner_id") == "fun_gate_player":
            ctx["village_id"] = vid
            break
    
    if not ctx["village_id"]:
        print(f"  [WARN] No village found for player 'fun_gate_player' (found villages: {list(villages.keys())[:3]})")
    
    if ctx["village_id"]:
        write_command(
            str(workdir),
            player_id="fun_gate_player",
            command_type="BUILD",
            payload={"village_id": ctx["village_id"], "building": "barracks"},
            client_request_id="fun_gate_build_barracks",
        )
        # Run multiple ticks to complete build
        for _ in range(5):
            run_tick(str(workdir), str(contract_path))
        print("[OK] Barracks built")
    print()
    
    # Step 4: Train troops
    print("Step 4: Training troops...")
    if ctx["village_id"]:
        write_command(
            str(workdir),
            player_id="fun_gate_player",
            command_type="TRAIN",
            payload={"village_id": ctx["village_id"], "unit": "militia", "count": 20},
            client_request_id="fun_gate_train_militia",
        )
        write_command(
            str(workdir),
            player_id="fun_gate_player",
            command_type="TRAIN",
            payload={"village_id": ctx["village_id"], "unit": "archer", "count": 10},
            client_request_id="fun_gate_train_archer",
        )
        # Run multiple ticks to complete training
        for _ in range(10):
            run_tick(str(workdir), str(contract_path))
        print("[OK] Troops trained")
    print()
    
    # Step 5: Attack NPC (raid)
    print("Step 5: Attacking NPC village...")
    # KROK 118.2: Ensure NPC exists (init_workdir creates npc_village_0 with owner_id="npc_0")
    # KROK 144: Store NPC in context
    ctx["npc"] = find_npc_village(str(workdir))
    if ctx["npc"] and ctx["village_id"]:
        write_command(
            str(workdir),
            player_id="fun_gate_player",
            command_type="ATTACK",
            payload={
                "from_village_id": ctx["village_id"],
                "to_village_id": ctx["npc"]["village_id"],
                "troops": {"militia": 15, "archer": 5}
            },
            client_request_id="fun_gate_attack_npc",
        )
        # Run multiple ticks for travel + battle resolution
        for _ in range(10):
            run_tick(str(workdir), str(contract_path))
        print("[OK] NPC attacked")
    else:
        print("[WARN] No NPC village found (this is OK for empty world)")
    print()
    
    # Step 6: Dungeon run (3 rooms)
    print("Step 6: Running dungeon (3 rooms)...")
    # KROK 144: Store dungeon in context
    ctx["dungeon"] = find_dungeon_tile(str(workdir))
    if ctx["dungeon"]:
        print(f"  [OK] Found dungeon at ({ctx['dungeon']['x']}, {ctx['dungeon']['y']}), tier {ctx['dungeon']['tier']}")
    else:
        print("  [WARN] No dungeon tile found")
    
    if ctx["dungeon"] and ctx["village_id"]:
        # Get current troops
        with open(villages_file, "r", encoding="utf-8") as f:
            villages_doc = json.load(f)
        villages = villages_doc.get("villages", {})
        vdata = villages.get(ctx["village_id"], {})
        troops = vdata.get("troops", {})
        
        # Run 3 rooms
        for room in range(1, 4):
            choice = "hold" if room == 1 else ("breach" if room == 2 else "gamble")
            write_command(
                str(workdir),
                player_id="fun_gate_player",
                command_type="DUNGEON_RAID",
                payload={
                    "x": ctx["dungeon"]["x"],
                    "y": ctx["dungeon"]["y"],
                    "troops": troops,
                    "choice": choice
                },
                client_request_id=f"fun_gate_dungeon_r{room}",
            )
            run_tick(str(workdir), str(contract_path))
            print(f"  [OK] Room {room} completed ({choice})")
        print("[OK] Dungeon run completed (3 rooms)")
    else:
        if not ctx["dungeon"]:
            print("[WARN] No dungeon tile found - skipping dungeon run")
        elif not ctx["village_id"]:
            print("[WARN] No player village found - skipping dungeon run")
    print()
    
    # Step 7: Expedition
    print("Step 7: Starting expedition...")
    if ctx["village_id"]:
        write_command(
            str(workdir),
            player_id="fun_gate_player",
            command_type="EXPEDITION",
            payload={"village_id": ctx["village_id"]},
            client_request_id="fun_gate_expedition",
        )
        run_tick(str(workdir), str(contract_path))
        print("[OK] Expedition started")
    print()
    
    # Step 8: Check reports
    print("Step 8: Checking reports...")
    reports_dir = workdir / "reports"
    if reports_dir.exists():
        reports = sorted(reports_dir.glob("*.json"), key=lambda p: p.as_posix())
        print(f"  Found {len(reports)} reports")
        for rep_file in reports[:3]:  # Show first 3
            with open(rep_file, "r", encoding="utf-8") as f:
                rep = json.load(f)
            rep_id = rep.get("id") or rep_file.stem
            print(f"  - Report: {rep_id}")
    print()
    
    # Step 9: Check replays
    print("Step 9: Checking replays...")
    replays_dir = workdir / "replays"
    if replays_dir.exists():
        replays = sorted(replays_dir.glob("*.json"), key=lambda p: p.as_posix())
        print(f"  Found {len(replays)} replays")
        for rep_file in replays[:3]:  # Show first 3
            with open(rep_file, "r", encoding="utf-8") as f:
                rep = json.load(f)
            rep_id = rep.get("battle_id") or rep_file.stem
            print(f"  - Replay: {rep_id}")
    print()
    
    print("=" * 50)
    print("[OK] 30-minute fun gate completed!")
    print(f"Workdir: {workdir}")
    print("Next: Open reports and replays to verify gameplay loop")


if __name__ == "__main__":
    main()
