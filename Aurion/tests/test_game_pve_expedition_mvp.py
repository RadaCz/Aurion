"""Test PvE expedition MVP (D2)."""

import json
import tempfile
from pathlib import Path

import pytest

from game.mvp.pve_expedition_mvp_v1 import run_expedition_mvp, resolve_expedition_mvp


def test_game_pve_expedition_mvp_create_and_resolve():
    """Test creating expedition and resolving choices."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        (workdir / "ops").mkdir(parents=True)
        
        # Create minimal expedition nodes file (if needed)
        nodes_dir = repo_root / "game" / "content" / "expeditions"
        nodes_dir.mkdir(parents=True, exist_ok=True)
        nodes_file = nodes_dir / "expedition_nodes_v1.json"
        
        # Create minimal node graph for testing
        nodes_data = {
            "schema": "expedition_nodes_v1",
            "version": 1,
            "tiers": {
                "t1": {
                    "start_node": "start",
                    "nodes": {
                        "start": {
                            "type": "entry",
                            "choices": [
                                {"id": "A", "next": "combat_1", "effects": [{"type": "grant_resources", "wood": 10}]},
                                {"id": "B", "next": "loot_1", "effects": [{"type": "grant_item", "item_id": "sword", "qty": 1}]},
                            ],
                        },
                        "combat_1": {
                            "type": "combat",
                            "choices": [
                                {"id": "A", "next": "end", "effects": [{"type": "battle_npc", "tier": 1}]},
                            ],
                        },
                        "loot_1": {
                            "type": "loot",
                            "choices": [
                                {"id": "A", "next": "end", "effects": [{"type": "grant_resources", "food": 5}]},
                            ],
                        },
                        "end": {
                            "type": "exit",
                            "choices": [],
                        },
                    },
                },
            },
        }
        nodes_file.write_text(json.dumps(nodes_data, sort_keys=True), encoding="utf-8")
        
        # Run expedition with choices
        result = run_expedition_mvp(
            repo_root=repo_root,
            workdir=workdir,
            expedition_id="test_exp_001",
            owner_id="player_001",
            tier="t1",
            start_tick=0,
            choices=["A", "A"],  # Start -> combat_1 -> end
        )
        
        # Verify result
        assert "expedition_id" in result
        assert result["expedition_id"] == "test_exp_001"
        assert "status" in result
        assert "export_path" in result
        assert "export_hash" in result
        
        # Verify export file exists
        export_path = Path(result["export_path"])
        assert export_path.exists(), "Export file should be created"
        assert export_path.name == "pve_last_run.json"
        
        # Verify export content
        with open(export_path, "r", encoding="utf-8") as f:
            export_data = json.load(f)
        
        assert export_data["schema"] == "pve_expedition_mvp_v1"
        assert export_data["expedition_id"] == "test_exp_001"
        assert export_data["owner_id"] == "player_001"
        assert export_data["tier"] == "t1"
        assert "choices_applied" in export_data
        assert export_data["choices_applied"] == ["A", "A"]
        assert "effects" in export_data
        assert len(export_data["effects"]) > 0
        
        # Verify hash matches
        import hashlib
        from aurion_core.canonical_json import canonical_dumps
        expected_hash = hashlib.sha256(canonical_dumps(export_data).encode("utf-8")).hexdigest()
        assert result["export_hash"] == expected_hash


def test_game_pve_expedition_mvp_single_choice():
    """Test resolving single expedition choice."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir) / "repo"
        workdir = Path(tmpdir) / "workdir"
        repo_root.mkdir()
        workdir.mkdir()
        (workdir / "ops").mkdir(parents=True)
        
        # Create minimal expedition nodes file
        nodes_dir = repo_root / "game" / "content" / "expeditions"
        nodes_dir.mkdir(parents=True, exist_ok=True)
        nodes_file = nodes_dir / "expedition_nodes_v1.json"
        
        nodes_data = {
            "schema": "expedition_nodes_v1",
            "version": 1,
            "tiers": {
                "t1": {
                    "start_node": "start",
                    "nodes": {
                        "start": {
                            "type": "entry",
                            "choices": [
                                {"id": "A", "next": "end", "effects": [{"type": "grant_resources", "wood": 10}]},
                            ],
                        },
                        "end": {
                            "type": "exit",
                            "choices": [],
                        },
                    },
                },
            },
        }
        nodes_file.write_text(json.dumps(nodes_data, sort_keys=True), encoding="utf-8")
        
        # Resolve single choice
        result = resolve_expedition_mvp(
            repo_root=repo_root,
            workdir=workdir,
            expedition_id="test_exp_002",
            owner_id="player_002",
            tier="t1",
            start_tick=0,
            choice_id="A",
        )
        
        # Verify result
        assert result["expedition_id"] == "test_exp_002"
        assert "export_path" in result
        assert "export_hash" in result
        
        # Verify export file
        export_path = Path(result["export_path"])
        assert export_path.exists(), "Export file should be created"
