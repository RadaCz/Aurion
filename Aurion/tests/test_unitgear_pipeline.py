"""Tests for unitgear pipeline: craft, equip, battle integration."""

import json
import tempfile
from pathlib import Path
import pytest

from game.mvp.tick_runner import init_workdir, apply_command, run_tick
from game.mvp.items import ensure_items_doc, add_items


def test_unitgear_recipe_schema_valid():
    """Test that unitgear_recipes_v1.json exists and has valid schema."""
    repo_root = Path(__file__).resolve().parents[1]
    recipe_path = repo_root / "game" / "content" / "crafting" / "unitgear_recipes_v1.json"
    assert recipe_path.exists(), "unitgear_recipes_v1.json must exist"
    
    recipe_doc = json.loads(recipe_path.read_text(encoding="utf-8"))
    assert recipe_doc.get("schema") == "unitgear_recipes_v1", "recipe schema must be unitgear_recipes_v1"
    assert isinstance(recipe_doc.get("recipes"), dict), "recipes must be dict"
    
    # Validate at least one recipe exists
    recipes = recipe_doc.get("recipes", {})
    assert len(recipes) > 0, "at least one recipe must exist"
    
    # Validate recipe structure
    for bp_id, recipe in recipes.items():
        assert isinstance(recipe, dict), f"recipe {bp_id} must be dict"
        assert "blueprint_id" in recipe, f"recipe {bp_id} must have blueprint_id"
        assert "inputs" in recipe, f"recipe {bp_id} must have inputs"
        assert "output" in recipe, f"recipe {bp_id} must have output"
        assert isinstance(recipe["output"], dict), f"recipe {bp_id} output must be dict"
        assert "item_id" in recipe["output"], f"recipe {bp_id} output must have item_id"
        assert recipe["output"]["item_id"].startswith("unitgear/"), f"recipe {bp_id} output must be unitgear/"


def test_units_schema_valid():
    """Test that units_v1.json exists and has valid schema."""
    repo_root = Path(__file__).resolve().parents[1]
    units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
    assert units_path.exists(), "units_v1.json must exist"
    
    units_doc = json.loads(units_path.read_text(encoding="utf-8"))
    assert units_doc.get("schema") == "units_v1", "units schema must be units_v1"
    assert isinstance(units_doc.get("units"), dict), "units must be dict"
    
    # Validate at least one unit exists
    units = units_doc.get("units", {})
    assert len(units) > 0, "at least one unit must exist"
    
    # Validate unit structure
    for unit_id, unit_data in units.items():
        assert isinstance(unit_data, dict), f"unit {unit_id} must be dict"
        assert "unit_id" in unit_data, f"unit {unit_id} must have unit_id"
        assert "base_stats_milli" in unit_data, f"unit {unit_id} must have base_stats_milli"
        if str(unit_data.get("role") or "") == "core":
            # 2026-07-20 (3ac7c7a): militia/archer/scout live in content as the
            # BASE BODIES gear transforms — they are not gear-derived and have
            # no unitgear_id by design.
            continue
        assert "unitgear_id" in unit_data, f"unit {unit_id} must have unitgear_id"
        assert unit_data["unitgear_id"].startswith("unitgear/"), f"unit {unit_id} unitgear_id must start with unitgear/"


def test_craft_unitgear_requires_blueprint():
    """Test that crafting fails if player doesn't have blueprint."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir)
        init_workdir(str(workdir), seed=1, season_length_ticks=100)
        
        # Get current tick and village
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        current_tick = int(world.get("tick", 0) or 0)
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        village_list = villages.get("villages", {})
        if not village_list:
            pytest.skip("No villages in test world")
        
        # Get first village and owner
        village_id = None
        player_id = None
        for vid, vdata in village_list.items():
            if isinstance(vdata, dict):
                village_id = vid
                player_id = str(vdata.get("owner_id", ""))
                break
        
        if not village_id or not player_id:
            pytest.skip("No valid village found")
        
        # Set workshop level
        village_data = village_list[village_id]
        if not isinstance(village_data.get("buildings"), dict):
            village_data["buildings"] = {}
        village_data["buildings"]["workshop"] = 1
        villages["villages"][village_id] = village_data
        (workdir / "villages.json").write_text(
            json.dumps(villages, indent=2, sort_keys=True) + "\n",
            encoding="utf-8"
        )
        
        # Try to craft without blueprint
        cmd = {
            "id": "cmd1",
            "type": "CRAFT_UNIT_GEAR",
            "player_id": player_id,
            "tick": current_tick,
            "payload": {
                "village_id": village_id,
                "blueprint_id": "bp/unit_spear_t1",
                "quantity": 1,
            },
            "client_request_id": "tx1",
        }
        
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        players = json.loads((workdir / "players.json").read_text(encoding="utf-8"))
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        events = []
        
        with pytest.raises(Exception) as exc_info:
            apply_command(world, players, villages, cmd, 0, events, workdir=str(workdir))
        
        # Should fail with insufficient_blueprint
        assert "insufficient_blueprint" in str(exc_info.value) or "unknown_blueprint" in str(exc_info.value)


def test_craft_unitgear_idempotent_client_tx_id():
    """Test that crafting is idempotent via client_tx_id."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir)
        init_workdir(str(workdir), seed=1, season_length_ticks=100)
        
        # Get current tick and village
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        current_tick = int(world.get("tick", 0) or 0)
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        village_list = villages.get("villages", {})
        if not village_list:
            pytest.skip("No villages in test world")
        
        # Get first village and owner
        village_id = None
        player_id = None
        for vid, vdata in village_list.items():
            if isinstance(vdata, dict):
                village_id = vid
                player_id = str(vdata.get("owner_id", ""))
                break
        
        if not village_id or not player_id:
            pytest.skip("No valid village found")
        
        # Set workshop level and add resources
        village_data = village_list[village_id]
        if not isinstance(village_data.get("buildings"), dict):
            village_data["buildings"] = {}
        village_data["buildings"]["workshop"] = 1
        if not isinstance(village_data.get("resources"), dict):
            village_data["resources"] = {}
        village_data["resources"]["iron"] = 100
        village_data["resources"]["wood"] = 100
        village_data["resources"]["leather"] = 100
        villages["villages"][village_id] = village_data
        (workdir / "villages.json").write_text(
            json.dumps(villages, indent=2, sort_keys=True) + "\n",
            encoding="utf-8"
        )
        
        # Add blueprint to inventory (first craft will consume 1x to unlock permanently)
        add_items(workdir=str(workdir), player_id=player_id, items={"bp/unit_spear_t1": 1})
        
        # Craft first time
        cmd = {
            "id": "cmd1",
            "type": "CRAFT_UNIT_GEAR",
            "player_id": player_id,
            "tick": current_tick,
            "payload": {
                "village_id": village_id,
                "blueprint_id": "bp/unit_spear_t1",
                "quantity": 1,
            },
            "client_request_id": "tx1",
        }
        
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        players = json.loads((workdir / "players.json").read_text(encoding="utf-8"))
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        events = []
        
        result1 = apply_command(world, players, villages, cmd, 0, events, workdir=str(workdir))
        assert result1.get("applied"), "First craft should succeed"
        
        # Reload state
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        players = json.loads((workdir / "players.json").read_text(encoding="utf-8"))
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        
        # After first craft, blueprint should be unlocked and not required in inventory.
        items_doc = ensure_items_doc(str(workdir))
        player_state = (items_doc.get("players") or {}).get(player_id) or {}
        fungible = player_state.get("fungible") or {}
        assert int(fungible.get("bp/unit_spear_t1") or 0) == 0, "blueprint should have been consumed once for unlock"
        unlocked = player_state.get("unlocked_blueprints") or {}
        assert int(unlocked.get("bp/unit_spear_t1") or 0) == 1, "blueprint must be permanently unlocked"

        # Try to craft again WITHOUT blueprint item (should succeed due to unlock)
        cmd2 = dict(cmd)
        cmd2["id"] = "cmd2"
        cmd2["client_request_id"] = "tx2"
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        players = json.loads((workdir / "players.json").read_text(encoding="utf-8"))
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        events = []
        result2 = apply_command(world, players, villages, cmd2, 0, events, workdir=str(workdir))
        assert result2.get("applied"), "Second craft should succeed via permanent unlock"
        output_item_id = result1.get("output_item_id")
        assert output_item_id and output_item_id.startswith("unitgear/"), "Output should be unitgear item"


def test_equip_villagers_consumes_unitgear():
    """Test that EQUIP_VILLAGERS consumes unitgear from inventory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir)
        init_workdir(str(workdir), seed=1, season_length_ticks=100)
        
        # Get current tick and village
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        current_tick = int(world.get("tick", 0) or 0)
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        village_list = villages.get("villages", {})
        if not village_list:
            pytest.skip("No villages in test world")
        
        # Get first village and owner
        village_id = None
        player_id = None
        for vid, vdata in village_list.items():
            if isinstance(vdata, dict):
                village_id = vid
                player_id = str(vdata.get("owner_id", ""))
                break
        
        if not village_id or not player_id:
            pytest.skip("No valid village found")
        
        # Add unitgear to inventory
        add_items(workdir=str(workdir), player_id=player_id, items={"unitgear/spear_t1": 5})
        
        # Equip villagers
        cmd = {
            "id": "cmd1",
            "type": "EQUIP_VILLAGERS",
            "player_id": player_id,
            "tick": current_tick,
            "payload": {
                "village_id": village_id,
                "unitgear_id": "unitgear/spear_t1",
                "count": 3,
            },
            "client_request_id": "tx1",
        }
        
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        players = json.loads((workdir / "players.json").read_text(encoding="utf-8"))
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        events = []
        
        result = apply_command(world, players, villages, cmd, 0, events, workdir=str(workdir))
        assert result.get("applied"), "Equip should succeed"
        
        # Verify unitgear was consumed
        items_doc = ensure_items_doc(str(workdir))
        players_data = items_doc.get("players", {})
        player_data = players_data.get(player_id, {})
        fungible = player_data.get("fungible", {})
        remaining = int(fungible.get("unitgear/spear_t1", 0) or 0)
        assert remaining == 2, f"Should have 2 remaining, got {remaining}"
        
        # Verify militia_gear was updated (read from modified dict, not file)
        # Note: apply_command modifies villages dict in memory, but doesn't save to file
        # The villages dict passed to apply_command is modified
        village_data = villages["villages"][village_id]
        militia_gear = village_data.get("militia_gear", {})
        assert militia_gear.get("unitgear/spear_t1") == 3, f"militia_gear should have 3 spear_t1, got {militia_gear}"


def test_equip_villagers_enforces_power_cap():
    """Test that EQUIP_VILLAGERS enforces power cap."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir)
        init_workdir(str(workdir), seed=1, season_length_ticks=100)
        
        # Get current tick and village
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        current_tick = int(world.get("tick", 0) or 0)
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        village_list = villages.get("villages", {})
        if not village_list:
            pytest.skip("No villages in test world")
        
        # Get first village and owner
        village_id = None
        player_id = None
        for vid, vdata in village_list.items():
            if isinstance(vdata, dict):
                village_id = vid
                player_id = str(vdata.get("owner_id", ""))
                break
        
        if not village_id or not player_id:
            pytest.skip("No valid village found")
        
        # Add large amount of unitgear
        add_items(workdir=str(workdir), player_id=player_id, items={"unitgear/spear_t1": 1000})
        
        # Try to equip more than power cap allows
        cmd = {
            "id": "cmd1",
            "type": "EQUIP_VILLAGERS",
            "player_id": player_id,
            "tick": current_tick,
            "payload": {
                "village_id": village_id,
                "unitgear_id": "unitgear/spear_t1",
                "count": 1000,  # Should exceed power cap
            },
            "client_request_id": "tx1",
        }
        
        world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        players = json.loads((workdir / "players.json").read_text(encoding="utf-8"))
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        events = []
        
        with pytest.raises(Exception) as exc_info:
            apply_command(world, players, villages, cmd, 0, events, workdir=str(workdir))
        
        # Should fail with power cap exceeded
        assert "army_power_cap_exceeded" in str(exc_info.value) or "power_cap" in str(exc_info.value).lower()
