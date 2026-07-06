"""Test PvP raid MVP (D3)."""

import json
import tempfile
from pathlib import Path

import pytest

from game.mvp.pvp_raid_mvp_v1 import run_raid_mvp, _enforce_loot_invariants


def test_game_pvp_raid_mvp_loot_invariants():
    """Test that loot invariants are enforced (no negative, caps)."""
    # Test negative values become 0
    loot1 = {"resources": {"wood": -10, "food": 5}}
    normalized1 = _enforce_loot_invariants(loot1)
    assert normalized1["resources"]["wood"] == 0, "Negative loot should become 0"
    assert normalized1["resources"]["food"] == 5, "Positive loot should remain"
    
    # Test caps (1M max)
    loot2 = {"resources": {"wood": 2_000_000, "food": 500_000}}
    normalized2 = _enforce_loot_invariants(loot2)
    assert normalized2["resources"]["wood"] == 1_000_000, "Loot should be capped at 1M"
    assert normalized2["resources"]["food"] == 500_000, "Loot under cap should remain"
    
    # Test items normalization
    loot3 = {"items": ["sword", "shield", None, ""]}
    normalized3 = _enforce_loot_invariants(loot3)
    assert normalized3["items"] == ["sword", "shield"], "Items should be filtered and normalized"


def test_game_pvp_raid_mvp_resolve_and_export():
    """Test resolving raid and exporting to game/out/pvp_last_raid.json."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        (workdir / "ops").mkdir(parents=True)
        
        # Create minimal units database
        units_dir = repo_root / "game" / "content" / "units"
        units_dir.mkdir(parents=True, exist_ok=True)
        units_file = units_dir / "units_v1.json"
        units_data = {
            "schema": "units_v1",
            "units": {
                "light_cav_t1": {
                    "tags": ["raider"],
                    "base_stats_milli": {
                        "power": 16000,
                        "defense": 900,
                    },
                },
                "archer_t1": {
                    "tags": [],
                    "base_stats_milli": {
                        "power": 12000,
                        "defense": 850,
                    },
                },
            },
        }
        units_file.write_text(json.dumps(units_data, sort_keys=True), encoding="utf-8")
        
        # Create minimal villages
        villages_data = {
            "villages": {
                "village_001": {
                    "owner_id": "player_001",
                    "resources": {"wood": 100, "food": 50},
                },
                "village_002": {
                    "owner_id": "player_002",
                    "resources": {"wood": 200, "food": 100},
                },
            },
        }
        villages_file = workdir / "villages.json"
        villages_file.write_text(json.dumps(villages_data, sort_keys=True), encoding="utf-8")
        
        # Run raid
        result = run_raid_mvp(
            repo_root=repo_root,
            workdir=workdir,
            raid_id="raid_001",
            attacker_vid="village_001",
            defender_vid="village_002",
            attacker_id="player_001",
            unit_counts={"light_cav_t1": 10, "archer_t1": 5},
            tick=0,
            travel_ticks=1,
        )
        
        # Verify result
        assert "raid_id" in result
        assert result["raid_id"] == "raid_001"
        assert "result" in result
        assert "loot" in result
        assert "export_path" in result
        assert "export_hash" in result
        
        # Verify export file exists
        export_path = Path(result["export_path"])
        assert export_path.exists(), "Export file should be created"
        assert export_path.name == "pvp_last_raid.json"
        
        # Verify export content
        with open(export_path, "r", encoding="utf-8") as f:
            export_data = json.load(f)
        
        assert export_data["schema"] == "pvp_raid_mvp_v1"
        assert export_data["raid_id"] == "raid_001"
        assert export_data["attacker_vid"] == "village_001"
        assert export_data["defender_vid"] == "village_002"
        assert "loot" in export_data
        assert "result" in export_data
        
        # Verify loot invariants
        loot = export_data["loot"]
        if "resources" in loot:
            for resource, value in loot["resources"].items():
                assert value >= 0, f"Resource {resource} should be non-negative"
                assert value <= 1_000_000, f"Resource {resource} should be capped at 1M"
        
        # Verify hash matches
        import hashlib
        from aurion_core.canonical_json import canonical_dumps
        expected_hash = hashlib.sha256(canonical_dumps(export_data).encode("utf-8")).hexdigest()
        assert result["export_hash"] == expected_hash
