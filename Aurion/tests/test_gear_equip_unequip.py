"""KROK 102.3: Test EQUIP_GEAR and UNEQUIP_GEAR commands."""
import json
from pathlib import Path
import pytest

from game.client_writer import write_command
from game.gear.hero_gear_state_v1 import equipped_map
from game.mvp.tick_runner import init_workdir, run_tick


@pytest.fixture
def workdir(tmp_path: Path):
    """Create workdir with initialized world and player."""
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=123, season_length_ticks=100)
    (wd / "contract.json").write_text(
        json.dumps({"schema": "contract_v0", "world_seed": "123"}, indent=2), encoding="utf-8"
    )

    write_command(
        str(wd),
        player_id="player1",
        command_type="REGISTER",
        payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 5, "y": 5},
        client_request_id="test_register",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    
    # Create inventory with an equipment item
    inv = {
        "schema": "inventory_v1",
        "items": [
            {
                "item_id": "weapon_1",
                "type": "equipment",
                "slot": "weapon",
                "rarity": "common",
                "affix": "damage_boost",
                "owner_id": "player1"
            }
        ],
        "equipped": {}
    }
    (wd / "inventory.json").write_text(json.dumps(inv, indent=2), encoding="utf-8")
    
    return wd


def test_equip_gear(workdir: Path):
    """Test EQUIP_GEAR command."""
    write_command(
        str(workdir),
        player_id="player1",
        command_type="EQUIP_GEAR",
        payload={"item_id": "weapon_1", "slot": "weapon"},
        client_request_id="test_equip",
    )
    
    result = run_tick(str(workdir), str(workdir / "contract.json"))
    assert isinstance(result, dict)
    
    # Check inventory was updated
    inv_doc = json.loads((workdir / "inventory.json").read_text(encoding="utf-8"))
    equipped = equipped_map(inv_doc, "player1")
    assert equipped.get("weapon") == "weapon_1"


def test_unequip_gear(workdir: Path):
    """Test UNEQUIP_GEAR command."""
    # First equip
    write_command(
        str(workdir),
        player_id="player1",
        command_type="EQUIP_GEAR",
        payload={"item_id": "weapon_1", "slot": "weapon"},
        client_request_id="test_equip",
    )
    run_tick(str(workdir), contract_path=str(workdir / "contract.json"))
    
    # Then unequip
    write_command(
        str(workdir),
        player_id="player1",
        command_type="UNEQUIP_GEAR",
        payload={"slot": "weapon"},
        client_request_id="test_unequip",
    )
    
    result = run_tick(str(workdir), str(workdir / "contract.json"))
    assert isinstance(result, dict)
    
    # Check inventory was updated
    inv_doc = json.loads((workdir / "inventory.json").read_text(encoding="utf-8"))
    equipped = equipped_map(inv_doc, "player1")
    assert "weapon" not in equipped or equipped.get("weapon") is None


def test_equip_gear_invalid_slot(workdir: Path):
    """Test EQUIP_GEAR with invalid slot - should be rejected at validation."""
    import pytest
    from game.client_writer import WriterError
    
    # This should fail at write_command validation level
    with pytest.raises(WriterError, match="invalid_payload"):
        write_command(
            str(workdir),
            player_id="player1",
            command_type="EQUIP_GEAR",
            payload={"item_id": "weapon_1", "slot": "invalid"},
            client_request_id="test_equip_invalid",
        )
