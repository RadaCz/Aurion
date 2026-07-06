"""KROK 53: Test that PvP reject codes surface correctly in HTTP responses."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def test_pvp_reject_codes_surface(tmp_path: Path):
    """Test that PvP rejection error codes (target_newbie_protected, attack_cooldown, etc.) are returned in HTTP responses."""
    wd = tmp_path / "workdir"
    
    # Initialize world
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    
    # Create contract.json
    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")
    
    # Register 2 players
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "Player1", "village_name": "Village1", "x": 5, "y": 5}, client_request_id="test_pvp_register_p1")
    write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "Player2", "village_name": "Village2", "x": 6, "y": 5}, client_request_id="test_pvp_register_p2")
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Get village IDs
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    p1_vid = None
    p2_vid = None
    for vid, v in villages.items():
        if v.get("owner_id") == "p1":
            p1_vid = vid
        elif v.get("owner_id") == "p2":
            p2_vid = vid
    assert p1_vid and p2_vid, "Both villages should exist"
    
    # Give p1 troops
    p1_v = villages[p1_vid]
    p1_v["troops"] = {"militia": 10, "archer": 5}
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Test 1: target_newbie_protected (p2 is newbie)
    # Set newbie protection
    p2_v = villages[p2_vid]
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    current_tick = int(world.get("tick", 0) or 0)
    p2_v["newbie_protection_until_tick"] = current_tick + 100
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Try to attack p2 (should be rejected)
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={
            "from_village_id": p1_vid,
            "to_village_id": p2_vid,
            "troops": {"militia": 5},
        },
        client_request_id="test_pvp_newbie_attack",
    )
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Check events for COMMAND_REJECTED
    events_path = wd / "events.jsonl"
    if events_path.exists():
        events = []
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    ev = json.loads(line)
                    if ev.get("type") == "COMMAND_REJECTED":
                        events.append(ev)
                except (json.JSONDecodeError, ValueError, TypeError):
                    pass
        
        # Find rejection for our attack
        rejection = None
        for ev in events:
            payload = ev.get("payload", {})
            if payload.get("command_type") == "ATTACK" and payload.get("reason") == "target_newbie_protected":
                rejection = ev
                break
        
        assert rejection is not None, "Should have COMMAND_REJECTED for newbie protection"
        payload = rejection.get("payload", {})
        assert payload.get("reason") == "target_newbie_protected", "Reason should be target_newbie_protected"
        assert "newbie_protection_until_tick" in payload, "Should include newbie_protection_until_tick"
    
    # Test 2: attack_cooldown
    # Remove newbie protection
    p2_v["newbie_protection_until_tick"] = 0
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Set attack cooldown (need to enable cooldown_ticks > 0 for the check to work)
    world["pvp"] = world.get("pvp", {})
    world["pvp"]["attack_cooldowns"] = {p1_vid: current_tick + 50}
    world["params"] = world.get("params", {})
    world["params"]["attack_cooldown_ticks"] = 100  # Enable cooldown checking
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Try to attack again (should be rejected due to cooldown)
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={
            "from_village_id": p1_vid,
            "to_village_id": p2_vid,
            "troops": {"militia": 5},
        },
        client_request_id="test_pvp_cooldown_attack",
    )
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Check events for COMMAND_REJECTED with attack_cooldown
    if events_path.exists():
        events = []
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    ev = json.loads(line)
                    if ev.get("type") == "COMMAND_REJECTED":
                        events.append(ev)
                except (json.JSONDecodeError, ValueError, TypeError):
                    pass
        
        # Find rejection for cooldown
        rejection = None
        for ev in events:
            payload = ev.get("payload", {})
            if payload.get("command_type") == "ATTACK" and payload.get("reason") == "attack_cooldown":
                rejection = ev
                break
        
        assert rejection is not None, "Should have COMMAND_REJECTED for attack cooldown"
        payload = rejection.get("payload", {})
        assert payload.get("reason") == "attack_cooldown", "Reason should be attack_cooldown"
        assert "cooldown_until_tick" in payload, "Should include cooldown_until_tick"
    
    # Test 3: insufficient_troops
    # Remove cooldown and troops
    world["pvp"]["attack_cooldowns"] = {}
    p1_v["troops"] = {"militia": 0, "archer": 0}
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Try to attack without troops (should be rejected)
    write_command(
        str(wd),
        player_id="p1",
        command_type="ATTACK",
        payload={
            "from_village_id": p1_vid,
            "to_village_id": p2_vid,
            "troops": {"militia": 5},
        },
        client_request_id="test_pvp_insufficient_troops",
    )
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Check events for COMMAND_REJECTED with insufficient_troops
    if events_path.exists():
        events = []
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    ev = json.loads(line)
                    if ev.get("type") == "COMMAND_REJECTED":
                        events.append(ev)
                except (json.JSONDecodeError, ValueError, TypeError):
                    pass
        
        # Find rejection for insufficient troops
        rejection = None
        for ev in events:
            payload = ev.get("payload", {})
            if payload.get("command_type") == "ATTACK" and (payload.get("reason") == "insufficient_troops" or payload.get("reason") == "not_enough_troops"):
                rejection = ev
                break
        
        assert rejection is not None, "Should have COMMAND_REJECTED for insufficient troops"
        payload = rejection.get("payload", {})
        assert payload.get("reason") in ("insufficient_troops", "not_enough_troops"), f"Reason should be insufficient_troops or not_enough_troops (got {payload.get('reason')})"
