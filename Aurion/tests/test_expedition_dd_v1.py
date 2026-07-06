"""Tests for expedition_dd_v1 module."""

import json
from pathlib import Path

import pytest

from game.mvp.expedition_dd_v1 import (
    apply_choice,
    create_run,
    load_dd_state,
    load_nodes,
    normalize_run_state,
    save_dd_state,
)


def test_expedition_dd_v1_deterministic_choice(tmp_path: Path) -> None:
    """Verify that identical inputs produce identical outputs."""
    workdir = str(tmp_path / "game_work")
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    
    # Create a run
    run1 = create_run("exp_001", "player_1", "t1", 100)
    run2 = dict(run1)  # Copy
    
    # Apply same choice to both runs
    run1_new, effects1 = apply_choice(run1, "A", tick=101)
    run2_new, effects2 = apply_choice(run2, "A", tick=101)
    
    # Verify deterministic output
    assert run1_new["current_node"] == run2_new["current_node"]
    assert run1_new["status"] == run2_new["status"]
    assert len(effects1) == len(effects2)
    assert run1_new["history"][-1]["choice_id"] == run2_new["history"][-1]["choice_id"]


def test_expedition_dd_v1_invalid_choice(tmp_path: Path) -> None:
    """Verify that invalid choice raises AssertionError."""
    workdir = str(tmp_path / "game_work")
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    
    run = create_run("exp_001", "player_1", "t1", 100)
    
    # Invalid choice should raise
    with pytest.raises(AssertionError, match="EXPEDITION_DD_CHOICE_INVALID"):
        apply_choice(run, "Z", tick=101)


def test_expedition_dd_v1_state_persistence(tmp_path: Path) -> None:
    """Verify state save/load works correctly."""
    workdir = str(tmp_path / "game_work")
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    (wd / "ops").mkdir(exist_ok=True)
    
    # Create state with runs
    doc = {
        "schema": "expedition_dd_state_v1",
        "runs": {
            "exp_001": create_run("exp_001", "player_1", "t1", 100),
            "exp_002": create_run("exp_002", "player_2", "t2", 101),
        }
    }
    
    save_dd_state(workdir, doc)
    
    # Load and verify
    loaded = load_dd_state(workdir)
    assert loaded["schema"] == "expedition_dd_state_v1"
    assert len(loaded["runs"]) == 2
    assert "exp_001" in loaded["runs"]
    assert "exp_002" in loaded["runs"]
    assert loaded["runs"]["exp_001"]["owner_id"] == "player_1"
    assert loaded["runs"]["exp_002"]["owner_id"] == "player_2"


def test_expedition_dd_v1_apply_choice_effects(tmp_path: Path) -> None:
    """Verify that effects are extracted correctly."""
    workdir = str(tmp_path / "game_work")
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    
    run = create_run("exp_001", "player_1", "t1", 100)
    
    # Navigate to n_left (which has effects)
    run, _ = apply_choice(run, "A", tick=101)  # Start -> left
    assert run["current_node"] == "n_left"
    
    # Apply choice that has effects (n_left -> A has grant_resources)
    run_new, effects = apply_choice(run, "A", tick=102)
    
    # Should move to next node
    assert run_new["current_node"] != run["current_node"]
    # Should have effects from n_left -> A
    assert len(effects) > 0
    # Check effect structure
    for eff in effects:
        assert "type" in eff
    # Verify grant_resources effect
    grant_eff = [e for e in effects if e.get("type") == "grant_resources"]
    assert len(grant_eff) > 0


def test_expedition_dd_v1_terminal_node(tmp_path: Path) -> None:
    """Verify that terminal nodes mark run as RESOLVED."""
    workdir = str(tmp_path / "game_work")
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    
    run = create_run("exp_001", "player_1", "t1", 100)
    
    # Navigate to terminal node (n_end has no choices)
    # Start -> A (left) -> A (search cache) -> n_end
    run, _ = apply_choice(run, "A", tick=101)  # Start -> left
    run, _ = apply_choice(run, "A", tick=102)  # Left -> end
    
    assert run["status"] == "RESOLVED"
    assert run["current_node"] == "n_end"


def test_expedition_dd_v1_normalize_run_state(tmp_path: Path) -> None:
    """Verify normalize_run_state handles edge cases."""
    # Test with None
    norm1 = normalize_run_state(None)
    assert norm1["expedition_id"] == ""
    assert norm1["status"] == "PENDING"
    
    # Test with partial dict
    norm2 = normalize_run_state({"expedition_id": "exp_001"})
    assert norm2["expedition_id"] == "exp_001"
    assert norm2["status"] == "PENDING"  # Default
    
    # Test with full dict
    run = create_run("exp_001", "player_1", "t1", 100)
    norm3 = normalize_run_state(run)
    assert norm3["expedition_id"] == "exp_001"
    assert norm3["status"] == "ACTIVE"
    assert norm3["current_node"] == "n_start"


def test_expedition_dd_v1_load_nodes(tmp_path: Path) -> None:
    """Verify load_nodes returns valid structure."""
    nodes = load_nodes()
    assert nodes["schema"] == "expedition_nodes_v1"
    assert "tiers" in nodes
    
    tiers = nodes.get("tiers", {})
    assert "t1" in tiers
    assert "t2" in tiers
    assert "t3" in tiers
    
    # Verify t1 has start_node and nodes
    t1 = tiers.get("t1", {})
    assert "start_node" in t1
    assert "nodes" in t1
    assert t1["start_node"] in t1["nodes"]
