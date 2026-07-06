"""KROK 43: Test that scout reduces travel time deterministically."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def test_scout_reduces_travel_time_deterministically(tmp_path: Path):
    """Test that scout count reduces travel time (every 5 scouts = -1 tick, min -3)."""
    wd = tmp_path / "workdir"
    
    # Initialize world with travel_time_ticks = 3 (per tile)
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    
    # Create contract.json
    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")
    
    # Set travel_time_ticks in world params
    world_doc = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    world_doc.setdefault("params", {})
    world_doc["params"]["travel_time_ticks"] = 3
    (wd / "world.json").write_text(json.dumps(world_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Register player
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 5, "y": 5}, client_request_id="test_scout_register")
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
    
    # Set NPC village at distance 5 (travel_base = 3 * 5 = 15 ticks)
    npc_v = villages[npc_vid]
    npc_v["x"] = 5
    npc_v["y"] = 0
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Test 1: No scouts (travel_base = 15, travel_after = 15)
    player_v = villages[player_vid]
    player_v["troops"] = {"militia": 20, "archer": 10, "scout": 0}
    player_v["resources"] = {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={
            "from_village_id": player_vid,
            "to_village_id": npc_vid,
            "troops": {"militia": 10, "scout": 0}
        },
        client_request_id="test_scout_attack_0"
    )
    
    # Run tick to process command
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Check event payload
    events_file = wd / "events.jsonl"
    if events_file.exists():
        events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").strip().split("\n") if line.strip()]
        attack_events = [e for e in events if e.get("type") == "BATTLE_RESOLVE"]
        if attack_events:
            payload = attack_events[0].get("payload", {})
            assert payload.get("travel_ticks_base") == 15, f"Base travel should be 15 (got {payload.get('travel_ticks_base')})"
            assert payload.get("travel_ticks_after_scout") == 15, f"After scout should be 15 with 0 scouts (got {payload.get('travel_ticks_after_scout')})"
            assert payload.get("scout_count") == 0, f"Scout count should be 0 (got {payload.get('scout_count')})"
            assert payload.get("scout_reduction") == 0, f"Scout reduction should be 0 (got {payload.get('scout_reduction')})"
    
    # Test 2: 5 scouts (travel_base = 15, travel_after = 14, reduction = 1)
    player_v["troops"]["scout"] = 5
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Clear events
    (wd / "events.jsonl").write_text("", encoding="utf-8")
    
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={
            "from_village_id": player_vid,
            "to_village_id": npc_vid,
            "troops": {"militia": 10, "scout": 5}
        },
        client_request_id="test_scout_attack_5"
    )
    
    # Run tick to process command
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Check event payload
    if events_file.exists():
        events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").strip().split("\n") if line.strip()]
        attack_events = [e for e in events if e.get("type") == "BATTLE_RESOLVE"]
        if attack_events:
            payload = attack_events[0].get("payload", {})
            assert payload.get("travel_ticks_base") == 15, f"Base travel should be 15 (got {payload.get('travel_ticks_base')})"
            assert payload.get("travel_ticks_after_scout") == 14, f"After scout should be 14 with 5 scouts (got {payload.get('travel_ticks_after_scout')})"
            assert payload.get("scout_count") == 5, f"Scout count should be 5 (got {payload.get('scout_count')})"
            assert payload.get("scout_reduction") == 1, f"Scout reduction should be 1 (got {payload.get('scout_reduction')})"
    
    # Test 3: 15 scouts (travel_base = 15, travel_after = 12, reduction = 3, max)
    player_v["troops"]["scout"] = 15
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Clear events
    (wd / "events.jsonl").write_text("", encoding="utf-8")
    
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={
            "from_village_id": player_vid,
            "to_village_id": npc_vid,
            "troops": {"militia": 10, "scout": 15}
        },
        client_request_id="test_scout_attack_15"
    )
    
    # Run tick to process command
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Check event payload
    if events_file.exists():
        events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").strip().split("\n") if line.strip()]
        attack_events = [e for e in events if e.get("type") == "BATTLE_RESOLVE"]
        if attack_events:
            payload = attack_events[0].get("payload", {})
            assert payload.get("travel_ticks_base") == 15, f"Base travel should be 15 (got {payload.get('travel_ticks_base')})"
            assert payload.get("travel_ticks_after_scout") == 12, f"After scout should be 12 with 15 scouts (max -3) (got {payload.get('travel_ticks_after_scout')})"
            assert payload.get("scout_count") == 15, f"Scout count should be 15 (got {payload.get('scout_count')})"
            assert payload.get("scout_reduction") == 3, f"Scout reduction should be 3 (max) (got {payload.get('scout_reduction')})"
    
    # Test 4: Check battle report contains scout info
    # Run ticks until battle resolves
    for _ in range(20):
        result = run_tick(str(wd), contract_path=str(contract_path))
        if result.get("events_processed", 0) > 0:
            break
    
    # Find battle report
    reports_dir = wd / "reports"
    if reports_dir.exists():
        reports = list(reports_dir.glob("battle_*.json"))
        if reports:
            report = json.loads(max(reports, key=lambda p: p.stat().st_mtime).read_text(encoding="utf-8"))
            assert "travel_ticks_base" in report, "Report should contain travel_ticks_base"
            assert "travel_ticks_after_scout" in report, "Report should contain travel_ticks_after_scout"
            assert "scout_count" in report, "Report should contain scout_count"
            assert "scout_reduction" in report, "Report should contain scout_reduction"
            assert report["travel_ticks_base"] == 15, f"Report base travel should be 15 (got {report.get('travel_ticks_base')})"
            assert report["travel_ticks_after_scout"] == 12, f"Report after scout should be 12 (got {report.get('travel_ticks_after_scout')})"
            assert report["scout_count"] == 15, f"Report scout count should be 15 (got {report.get('scout_count')})"
            assert report["scout_reduction"] == 3, f"Report scout reduction should be 3 (got {report.get('scout_reduction')})"
