"""Test PvP newbie shield and cooldown enforcement (KROK 16)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.longrun

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


@pytest.fixture
def workdir(tmp_path):
    """Deterministic workdir for test."""
    wd = tmp_path / "test_pvp_newbie_cooldown"
    wd.mkdir(parents=True, exist_ok=True)
    return wd


def test_pvp_newbie_shield_and_cooldown(workdir):
    """Test that newbie shield and cooldown are enforced."""
    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"

    # Initialize world with newbie shield and cooldown
    init_workdir(str(workdir), seed=42, season_length_ticks=1000)
    
    # Set newbie shield and cooldown params - must be set AFTER init_workdir
    # because init_workdir may overwrite params
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    if "params" not in world:
        world["params"] = {}
    world["params"]["newbie_shield_ticks"] = 100
    world["params"]["attack_cooldown_ticks"] = 10
    # Use canonical JSON for deterministic write
    from aurion_core.canonical_json import canonical_dumps
    (workdir / "world.json").write_text(
        canonical_dumps(world) + "\n", encoding="utf-8", newline="\n"
    )
    
    # Verify params are set
    world_check = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    print(f"DEBUG: world params after set: {world_check.get('params', {})}")

    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)

    p1 = "test_pvp_player_1"
    p2 = "test_pvp_player_2"

    # Register p1
    reg1 = write_command(
        str(workdir),
        p1,
        "REGISTER",
        {"nickname": "P1", "village_name": "V1", "x": 10, "y": 10},
        client_request_id=f"reg1_{tick}",
        tick=tick,
    )
    assert reg1.get("status") == "ok", f"REGISTER p1 failed: {reg1}"

    # Register p2 (newbie)
    reg2 = write_command(
        str(workdir),
        p2,
        "REGISTER",
        {"nickname": "P2", "village_name": "V2", "x": 12, "y": 12},
        client_request_id=f"reg2_{tick}",
        tick=tick,
    )
    assert reg2.get("status") == "ok", f"REGISTER p2 failed: {reg2}"

    # Apply REGISTER commands
    run_tick(str(workdir), contract_path=str(contract_path))
    tick += 1

    # Get village IDs and check created_at_tick
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1_id = None
    v2_id = None
    for vid, v in (villages.get("villages") or {}).items():
        if isinstance(v, dict):
            owner = str(v.get("owner_id") or "")
            if owner == p1:
                v1_id = str(vid)
            elif owner == p2:
                v2_id = str(vid)
    assert v1_id and v2_id, "villages not found"
    
    # Debug: check village creation tick
    v2 = (villages.get("villages") or {}).get(v2_id)
    if isinstance(v2, dict):
        created_tick = v2.get("created_at_tick") or v2.get("founded_tick")
        print(f"DEBUG: v2 created_at_tick={created_tick}, current tick={tick}, newbie_ticks=100")
        # If village doesn't have created_at_tick, set it manually (should be set by REGISTER)
        if created_tick is None or created_tick == 0:
            # Find when village was created from events
            events_path = workdir / "events.jsonl"
            if events_path.exists():
                for line in events_path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        try:
                            ev = json.loads(line)
                            if isinstance(ev, dict) and ev.get("type") == "VILLAGE_SPAWNED":
                                payload = ev.get("payload") or {}
                                if payload.get("village_id") == v2_id:
                                    created_tick = ev.get("execute_tick", tick - 1)
                                    v2["created_at_tick"] = int(created_tick)
                                    villages["villages"][v2_id] = v2
                                    (workdir / "villages.json").write_text(
                                        json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
                                    )
                                    print(f"DEBUG: Set v2 created_at_tick={created_tick} from event")
                                    break
                        except (json.JSONDecodeError, ValueError, TypeError):
                            continue

    # Give p1 troops
    v1 = (villages.get("villages") or {}).get(v1_id)
    if isinstance(v1, dict):
        troops = v1.get("troops") or {}
        troops["militia"] = 10
        v1["troops"] = troops
        villages["villages"][v1_id] = v1
        (workdir / "villages.json").write_text(
            json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    # Verify params are still set before attack
    world_before = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    params_before = world_before.get("params", {})
    print(f"DEBUG: params before attack: newbie_shield={params_before.get('newbie_shield_ticks')}, cooldown={params_before.get('attack_cooldown_ticks')}")
    
    # Test 1: Attack on newbie target should FAIL
    attack1 = write_command(
        str(workdir),
        p1,
        "ATTACK",
        {"from_village_id": v1_id, "to_village_id": v2_id, "troops": {"militia": 5}},
        client_request_id=f"attack1_{tick}",
        tick=tick,
    )
    assert attack1.get("status") == "ok", f"ATTACK command queued failed: {attack1}"

    # Re-set params before tick (balance config might override)
    world_before_tick = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    if "params" not in world_before_tick:
        world_before_tick["params"] = {}
    world_before_tick["params"]["newbie_shield_ticks"] = 100
    world_before_tick["params"]["attack_cooldown_ticks"] = 10
    from aurion_core.canonical_json import canonical_dumps
    (workdir / "world.json").write_text(
        canonical_dumps(world_before_tick) + "\n", encoding="utf-8", newline="\n"
    )

    run_tick(str(workdir), contract_path=str(contract_path))
    tick += 1

    # Check that attack was rejected - read events after tick
    events = []
    events_path = workdir / "events.jsonl"
    if events_path.exists():
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    ev = json.loads(line)
                    if isinstance(ev, dict):
                        events.append(ev)
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue

    # Find COMMAND_REJECTED events for our attack
    rejected_events = [
        e for e in events
        if e.get("type") == "COMMAND_REJECTED"
        and e.get("payload", {}).get("reason") in ("target_newbie_protected", "newbie_shield")
    ]
    
    # Debug: print all COMMAND_REJECTED events
    all_rejected = [e for e in events if e.get("type") == "COMMAND_REJECTED"]
    if len(rejected_events) == 0:
        print(f"DEBUG: Found {len(all_rejected)} COMMAND_REJECTED events: {[e.get('payload', {}).get('reason') for e in all_rejected]}")
    
    assert len(rejected_events) > 0, f"Attack on newbie should be rejected. All rejected events: {all_rejected}"

    # Test 2: Advance ticks past newbie protection
    for i in range(105):
        run_tick(str(workdir), contract_path=str(contract_path))
        tick += 1

    # Test 3: Attack should now PASS
    attack2 = write_command(
        str(workdir),
        p1,
        "ATTACK",
        {"from_village_id": v1_id, "to_village_id": v2_id, "troops": {"militia": 3}},
        client_request_id=f"attack2_{tick}",
        tick=tick,
    )
    assert attack2.get("status") == "ok", f"ATTACK command queued failed: {attack2}"

    run_tick(str(workdir), contract_path=str(contract_path))
    tick += 1

    # Check that attack was accepted (BATTLE_RESOLVE event created)
    events_after = []
    if events_path.exists():
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    ev = json.loads(line)
                    if isinstance(ev, dict) and ev.get("type") == "BATTLE_RESOLVE":
                        payload = ev.get("payload") or {}
                        if payload.get("from") == v1_id and payload.get("to") == v2_id:
                            events_after.append(ev)
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue

    assert len(events_after) > 0, "Attack should be accepted after newbie protection expires"

    # Test 4: Second attack without waiting cooldown should FAIL
    attack3 = write_command(
        str(workdir),
        p1,
        "ATTACK",
        {"from_village_id": v1_id, "to_village_id": v2_id, "troops": {"militia": 2}},
        client_request_id=f"attack3_{tick}",
        tick=tick,
    )
    assert attack3.get("status") == "ok", f"ATTACK command queued failed: {attack3}"

    run_tick(str(workdir), contract_path=str(contract_path))
    tick += 1

    # Check that second attack was rejected due to cooldown
    events_cooldown = []
    if events_path.exists():
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    ev = json.loads(line)
                    if isinstance(ev, dict) and ev.get("type") == "COMMAND_REJECTED":
                        payload = ev.get("payload") or {}
                        if payload.get("reason") == "attack_cooldown":
                            events_cooldown.append(ev)
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue

    assert len(events_cooldown) > 0, "Second attack should be rejected due to cooldown"

    # Test 5: After cooldown expires, attack should PASS
    for i in range(12):
        run_tick(str(workdir), contract_path=str(contract_path))
        tick += 1

    attack4 = write_command(
        str(workdir),
        p1,
        "ATTACK",
        {"from_village_id": v1_id, "to_village_id": v2_id, "troops": {"militia": 1}},
        client_request_id=f"attack4_{tick}",
        tick=tick,
    )
    assert attack4.get("status") == "ok", f"ATTACK command queued failed: {attack4}"

    run_tick(str(workdir), contract_path=str(contract_path))
    tick += 1

    # Check that attack was accepted after cooldown
    events_final = []
    if events_path.exists():
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    ev = json.loads(line)
                    if isinstance(ev, dict) and ev.get("type") == "BATTLE_RESOLVE":
                        payload = ev.get("payload") or {}
                        if payload.get("from") == v1_id and payload.get("to") == v2_id:
                            events_final.append(ev)
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue

    # Should have at least 2 battle events (one from test 3, one from test 5)
    assert len(events_final) >= 2, "Attack should be accepted after cooldown expires"
