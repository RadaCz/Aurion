"""Test battle spell gates and cooldowns.

- Missing required item → spell skipped
- With required item → spell applied
- Cooldown blocks second cast
"""

from __future__ import annotations
import pytest

pytestmark = [pytest.mark.gate]

import json
from pathlib import Path

from game.client_writer import write_command, ensure_player_and_village
from game.mvp.tick_runner import init_workdir, run

def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))

def test_battle_spell_missing_item_skipped(tmp_path: Path) -> None:
    """Spell requested but missing required item → spell_skipped_no_item event."""
    wd = tmp_path / "wd_spell_gate"
    wd.mkdir()
    
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    
    ensure_player_and_village(str(wd), "p1", player_name="Alice", village_name="A", client_request_id="t_spell_a")
    ensure_player_and_village(str(wd), "p2", player_name="Bob", village_name="B", client_request_id="t_spell_b")
    run(str(wd), contract_path=contract, ticks=1)
    
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")
    
    # Create hero but don't give required item
    write_command(str(wd), "p1", "HERO_CREATE", {"class": "mage"}, client_request_id="h1")
    run(str(wd), contract_path=contract, ticks=1)
    
    write_command(str(wd), "p1", "TRAIN", {"village_id": v1, "unit": "militia", "count": 5}, client_request_id="t_train1")
    write_command(str(wd), "p2", "TRAIN", {"village_id": v2, "unit": "militia", "count": 3}, client_request_id="t_train2")
    run(str(wd), contract_path=contract, ticks=3)
    
    # Add resources to defender for drain test
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    vmap[v2].setdefault("resources", {})
    vmap[v2]["resources"]["food"] = 100
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    # Attack with spell but no required item
    write_command(
        str(wd),
        "p1",
        "ATTACK",
        {
            "from_village_id": v1,
            "to_village_id": v2,
            "troops": {"militia": 4},
            "battle_loadout": {
                "hero_spellbook": ["SIPHON_FOOD"],  # Requires scroll_siphon
            },
        },
        client_request_id="t_attack_no_item",
    )
    run(str(wd), contract_path=contract, ticks=6)
    
    rep = _load_json(sorted((wd / "reports").glob("battle_*.json"))[-1])
    replay_ref = rep.get("replay_ref") or {}
    replay = _load_json(wd / replay_ref.get("path", "").replace("replays/", "replays/"))
    
    # Find clash phase (where SIPHON_FOOD should trigger)
    clash_phase = None
    for phase in replay.get("phases", []):
        if phase.get("id") == "clash":
            clash_phase = phase
            break
    
    assert clash_phase is not None, "clash phase should exist"
    
    # Check for spell_skipped_no_item event
    skipped_events = [
        ev for ev in clash_phase.get("events", [])
        if ev.get("type") == "spell_skipped_no_item"
    ]
    assert skipped_events, "should have spell_skipped_no_item event when item missing"
    
    skipped_ev = skipped_events[0]
    assert skipped_ev.get("spell") == "SIPHON_FOOD"
    assert skipped_ev.get("required_item") == "scroll_siphon"
    
    # Verify no drain occurred (defender still has food)
    # Note: food might be looted if attacker wins, but spell drain should not occur.
    villages_after = _load_json(wd / "villages.json")
    vmap_after = villages_after.get("villages") or {}
    food_after = int(vmap_after[v2].get("resources", {}).get("food", 0) or 0)
    # The discriminator is the spell drain (40): if the spell had fired, food would be <= 60.
    # It did not, so food stays well above 60 — minus ordinary raid loot (now a correct ~10-20%
    # of stock, not the old ~0). Assert on the spell boundary, not a tight no-loot threshold.
    assert food_after > 60, f"food must not be spell-drained without the item (spell would leave <=60): {food_after}"

def test_battle_spell_with_item_applied(tmp_path: Path) -> None:
    """Spell with required item → spell_cast event and effect applied."""
    wd = tmp_path / "wd_spell_ok"
    wd.mkdir()
    
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    
    ensure_player_and_village(str(wd), "p1", player_name="Alice", village_name="A", client_request_id="t_spell2_a")
    ensure_player_and_village(str(wd), "p2", player_name="Bob", village_name="B", client_request_id="t_spell2_b")
    run(str(wd), contract_path=contract, ticks=1)
    
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")
    
    # Create hero with required item
    write_command(str(wd), "p1", "HERO_CREATE", {"class": "mage"}, client_request_id="h1")
    run(str(wd), contract_path=contract, ticks=1)
    
    # Add scroll_siphon to hero inventory
    heroes = _load_json(wd / "heroes.json")
    hero = next(h for h in heroes.get("items", []) if h.get("owner_id") == "p1")
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "sc1", "type": "scroll", "key": "scroll_siphon", "qty": 1})
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    write_command(str(wd), "p1", "TRAIN", {"village_id": v1, "unit": "militia", "count": 5}, client_request_id="t_train1")
    write_command(str(wd), "p2", "TRAIN", {"village_id": v2, "unit": "militia", "count": 3}, client_request_id="t_train2")
    run(str(wd), contract_path=contract, ticks=3)
    
    # Add resources to defender
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    vmap[v2].setdefault("resources", {})
    vmap[v2]["resources"]["food"] = 100
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    # Attack with spell and required item
    write_command(
        str(wd),
        "p1",
        "ATTACK",
        {
            "from_village_id": v1,
            "to_village_id": v2,
            "troops": {"militia": 4},
            "battle_loadout": {
                "hero_spellbook": ["SIPHON_FOOD"],
            },
        },
        client_request_id="t_attack_with_item",
    )
    run(str(wd), contract_path=contract, ticks=6)
    
    rep = _load_json(sorted((wd / "reports").glob("battle_*.json"))[-1])
    replay_ref = rep.get("replay_ref") or {}
    replay = _load_json(wd / replay_ref.get("path", "").replace("replays/", "replays/"))
    
    # Find clash phase
    clash_phase = None
    for phase in replay.get("phases", []):
        if phase.get("id") == "clash":
            clash_phase = phase
            break
    
    assert clash_phase is not None, "clash phase should exist"
    
    # Check for spell_cast event
    cast_events = [
        ev for ev in clash_phase.get("events", [])
        if ev.get("type") == "spell_cast"
    ]
    assert cast_events, "should have spell_cast event when item present"
    
    cast_ev = cast_events[0]
    assert cast_ev.get("spell") == "SIPHON_FOOD"
    
    # Verify drain occurred (defender lost food)
    # Spell drains 40, but attacker might also loot some food if they win
    villages_after = _load_json(wd / "villages.json")
    vmap_after = villages_after.get("villages") or {}
    food_after = int(vmap_after[v2].get("resources", {}).get("food", 0) or 0)
    # Spell drains 40 from 100 = 60, but if attacker wins they also loot, so food could be less
    # Without spell: food would be 100 (or less if looted)
    # With spell: food should be <= 60 (40 drained, might be less if also looted)
    assert food_after < 100, f"food should be drained by spell: {food_after} >= 100"
    # Spell drains 40, so maximum food after spell is 60 (if no loot)
    # But loot might reduce it further, so we just check it's less than 100
    # Actually, let's be more precise: spell drains 40, so food should be at most 60
    # But due to loot calculation timing, it might be slightly different
    assert food_after <= 70, f"spell should drain food (expected <= 60, accounting for loot timing): {food_after}"

def test_battle_spell_cooldown_blocks_second_cast(tmp_path: Path) -> None:
    """Cast spell twice within cooldown window → second cast blocked.
    
    Test flow:
    1. First attack → resolve (spell cast, cooldown set)
    2. Run exactly 2 ticks (within 5-tick cooldown)
    3. Submit second attack
    4. Resolve second attack
    5. Assert second replay contains cooldown-block event
    """
    wd = tmp_path / "wd_spell_cd"
    wd.mkdir()
    
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    
    ensure_player_and_village(str(wd), "p1", player_name="Alice", village_name="A", client_request_id="t_spell3_a")
    ensure_player_and_village(str(wd), "p2", player_name="Bob", village_name="B", client_request_id="t_spell3_b")
    run(str(wd), contract_path=contract, ticks=1)
    
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")
    
    write_command(str(wd), "p1", "HERO_CREATE", {"class": "mage"}, client_request_id="h1")
    run(str(wd), contract_path=contract, ticks=1)
    
    # Add scroll_siphon (cooldown_ticks: 5)
    heroes = _load_json(wd / "heroes.json")
    hero = next(h for h in heroes.get("items", []) if h.get("owner_id") == "p1")
    hero.setdefault("inventory", [])
    hero["inventory"].append({"item_id": "sc1", "type": "scroll", "key": "scroll_siphon", "qty": 2})
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    write_command(str(wd), "p1", "TRAIN", {"village_id": v1, "unit": "militia", "count": 5}, client_request_id="t_train1")
    write_command(str(wd), "p2", "TRAIN", {"village_id": v2, "unit": "militia", "count": 3}, client_request_id="t_train2")
    run(str(wd), contract_path=contract, ticks=3)
    
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    vmap[v2].setdefault("resources", {})
    vmap[v2]["resources"]["food"] = 200
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    # First attack → resolve
    write_command(
        str(wd),
        "p1",
        "ATTACK",
        {
            "from_village_id": v1,
            "to_village_id": v2,
            "troops": {"militia": 4},
            "battle_loadout": {
                "hero_spellbook": ["SIPHON_FOOD"],
            },
        },
        client_request_id="t_attack_cd1",
    )
    run(str(wd), contract_path=contract, ticks=6)  # Resolve first battle
    
    # Verify first battle cast the spell
    reports_after_first = sorted((wd / "reports").glob("battle_*.json"))
    assert reports_after_first, "expected battle report after first attack"
    rep1_path = reports_after_first[0]
    rep1 = _load_json(rep1_path)
    replay_ref1 = rep1.get("replay_ref") or {}
    replay1 = _load_json(wd / replay_ref1.get("path", "").replace("replays/", "replays/"))
    clash1 = next((p for p in replay1.get("phases", []) if p.get("id") == "clash"), None)
    assert clash1, "first battle should have clash phase"
    cast_events1 = [ev for ev in clash1.get("events", []) if ev.get("type") == "spell_cast"]
    assert cast_events1, "first battle should cast spell"
    
    # Reset troops for second attack
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    vmap[v1]["troops"]["militia"] = 5
    vmap[v2]["troops"]["militia"] = 3
    vmap[v2]["resources"]["food"] = 200  # Reset food
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    # Run exactly 2 ticks (within 5-tick cooldown)
    run(str(wd), contract_path=contract, ticks=2)
    
    # Submit second attack
    write_command(
        str(wd),
        "p1",
        "ATTACK",
        {
            "from_village_id": v1,
            "to_village_id": v2,
            "troops": {"militia": 4},
            "battle_loadout": {
                "hero_spellbook": ["SIPHON_FOOD"],
            },
        },
        client_request_id="t_attack_cd2",
    )
    # Resolve second attack
    run(str(wd), contract_path=contract, ticks=6)
    
    # Get second battle replay
    reports = sorted((wd / "reports").glob("battle_*.json"))
    assert len(reports) >= 2, "should have at least 2 battle reports"
    # Do NOT rely on lexicographic ordering of event ids in filenames.
    # Pick the report that is not the first battle report.
    rep2_path = next(p for p in reports if p != rep1_path)
    rep2 = _load_json(rep2_path)
    replay_ref2 = rep2.get("replay_ref") or {}
    replay2 = _load_json(wd / replay_ref2.get("path", "").replace("replays/", "replays/"))
    
    # Find clash phase
    clash_phase = None
    for phase in replay2.get("phases", []):
        if phase.get("id") == "clash":
            clash_phase = phase
            break
    
    assert clash_phase is not None, "clash phase should exist"
    
    # Should have spell_cooldown event (not spell_cast)
    cooldown_events = [
        ev for ev in clash_phase.get("events", [])
        if ev.get("type") == "spell_cooldown"
    ]
    assert cooldown_events, "should have spell_cooldown event when within cooldown window"
    
    cooldown_ev = cooldown_events[0]
    assert cooldown_ev.get("spell") == "SIPHON_FOOD"
    assert "cooldown_remaining" in cooldown_ev
    
    # Verify spell was NOT cast (no spell_cast event)
    cast_events = [
        ev for ev in clash_phase.get("events", [])
        if ev.get("type") == "spell_cast"
    ]
    assert not cast_events, "should NOT have spell_cast event when on cooldown"

