"""Test master game loop integration (Game 1.1)."""

import json
import tempfile
from pathlib import Path

import pytest

from game.world.world_events_v1 import compute_world_events, export_world_events_snapshot
from game.world.region_effects_v1 import compute_region_effects, export_region_effects_snapshot
from game.alliance.governance_v1 import compute_alliance_governance, export_alliance_governance
from game.season.season_legacy_v1 import compute_season_legacy, export_season_legacy
from game.pvp.raid_consequences_v1 import compute_raid_consequences


def test_world_events_computation():
    """Test world events computation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        (workdir / "ops").mkdir(parents=True)
        
        # Create minimal world
        world_data = {"schema": "world_v1", "tick": 1000}
        (workdir / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        
        # Create dominance snapshot
        dominance_data = {
            "winners": [
                {"player_id": "player_001", "score": 15000},
            ],
        }
        (workdir / "ops" / "dominance_snapshot.json").write_text(
            json.dumps(dominance_data, sort_keys=True), encoding="utf-8"
        )
        
        # Create PvE last run
        (repo_root / "game" / "out").mkdir(parents=True)
        pve_data = {"schema": "pve_expedition_mvp_v1", "status": "RESOLVED", "tier": "t3"}
        (repo_root / "game" / "out" / "pve_last_run.json").write_text(
            json.dumps(pve_data, sort_keys=True), encoding="utf-8"
        )
        
        # Compute events
        events = compute_world_events(workdir=str(workdir), repo_root=repo_root)
        
        assert events.get("schema") == "world_events_v1"
        assert "active_events" in events
        assert "dungeon_modifiers" in events
        assert "pvp_bonuses" in events


def test_region_effects_computation():
    """Test region effects computation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        (workdir / "ops").mkdir(parents=True)
        
        # Create minimal world
        world_data = {"schema": "world_v1", "tick": 0}
        (workdir / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        
        # Create dominance snapshot
        dominance_data = {
            "winners": [
                {"player_id": "player_001", "score": 6000},
            ],
        }
        (workdir / "ops" / "dominance_snapshot.json").write_text(
            json.dumps(dominance_data, sort_keys=True), encoding="utf-8"
        )
        
        # Compute region effects
        effects = compute_region_effects(workdir=str(workdir), repo_root=repo_root)
        
        assert effects.get("schema") == "region_effects_v1"
        assert "region_effects" in effects
        assert "production_multipliers" in effects
        assert "market_fee_reductions" in effects


def test_alliance_governance_computation():
    """Test alliance governance computation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        
        # Create minimal world
        world_data = {"schema": "world_v1", "tick": 0}
        (workdir / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        
        # Create alliances
        alliances_data = {
            "alliances": {
                "TEST": {
                    "members": ["player_001", "player_002"],
                    "treasury": {"total": 100},
                },
            },
        }
        (workdir / "alliances.json").write_text(
            json.dumps(alliances_data, sort_keys=True), encoding="utf-8"
        )
        
        # Compute governance
        governance = compute_alliance_governance(workdir=str(workdir), repo_root=repo_root)
        
        assert governance.get("schema") == "alliance_governance_v1"
        assert "conflicts" in governance
        assert "decisions" in governance
        assert "investments" in governance


def test_season_legacy_computation():
    """Test season legacy computation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        (workdir / "ops").mkdir(parents=True)
        
        # Create minimal world
        world_data = {"schema": "world_v1", "tick": 0, "season_id": "season_001"}
        (workdir / "world.json").write_text(json.dumps(world_data, sort_keys=True), encoding="utf-8")
        
        # Create dominance snapshot
        dominance_data = {
            "winners": [
                {"player_id": "player_001", "score": 10000},
                {"player_id": "player_002", "score": 8000},
                {"player_id": "player_003", "score": 6000},
            ],
        }
        (workdir / "ops" / "dominance_snapshot.json").write_text(
            json.dumps(dominance_data, sort_keys=True), encoding="utf-8"
        )
        
        # Compute legacy
        legacy = compute_season_legacy(workdir=str(workdir), repo_root=repo_root)
        
        assert legacy.get("schema") == "season_legacy_v1"
        assert "permanent_unlocks" in legacy
        assert "relics" in legacy
        assert "world_history" in legacy


def test_pvp_consequences_computation():
    """Test PvP consequences computation."""
    raid_result = {
        "success": True,
        "attacker_losses": {"militia": 2},
        "defender_losses": {"archer": 5},
        "loot": {"wood": 100, "food": 50},
    }
    
    consequences = compute_raid_consequences(
        raid_result=raid_result,
        attacker_id="player_001",
        defender_id="player_002",
        tick=0,
    )
    
    assert consequences.get("schema") == "pvp_raid_consequences_v1"
    assert "losses" in consequences
    assert "gains" in consequences
    assert "debuffs" in consequences
    
    # Verify explicit losses
    assert "attacker" in consequences["losses"]
    assert "morale" in consequences["losses"]["attacker"]
    assert "fatigue" in consequences["losses"]["attacker"]
    
    # Verify explicit gains
    assert "attacker" in consequences["gains"]
    assert "region_pressure" in consequences["gains"]["attacker"]
    assert "intel_on_enemy" in consequences["gains"]["attacker"]
    
    # Verify debuffs
    assert "attacker" in consequences["debuffs"]
    assert "pve_efficiency_multiplier" in consequences["debuffs"]["attacker"]
