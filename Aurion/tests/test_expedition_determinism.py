"""Test expedition determinism: same seed + same choices = same result."""

from __future__ import annotations

import pytest
pytestmark = [pytest.mark.determinism]

import json
import tempfile
from pathlib import Path

def test_expedition_determinism_same_seed_same_choices():
    """Test that same seed + same choices produces identical results."""
    from game.mvp.tick_runner import init_workdir, apply_command
    from game.mvp.expedition_engine import start_run, resolve_run
    
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir)
        seed = 42
        init_workdir(str(workdir), seed=seed, season_length_ticks=1000)
        
        # Load world state
        world1 = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        tick = int(world1.get("tick", 0) or 0)
        
        # Create expedition run (first time)
        player_id = "p1"
        epoch_id = int(world1.get("epoch_id", 1) or 1)
        run_id1 = "run_1"
        mission_id = "beta"
        repo_root = Path(__file__).resolve().parents[1]
        
        run1 = start_run(
            player_id=player_id,
            epoch_id=epoch_id,
            tick=tick,
            run_id=run_id1,
            mission_id=mission_id,
            repo_root=repo_root
        )
        
        # Resolve with choice "A"
        result1 = resolve_run(
            run1,
            choice="A",
            tick=tick,
            stat_mod=0,
            loot_mult=1.0,
            workdir=str(workdir),
            repo_root=repo_root
        )
        
        # Reinitialize with same seed
        init_workdir(str(workdir), seed=seed, season_length_ticks=1000)
        world2 = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
        tick2 = int(world2.get("tick", 0) or 0)
        epoch_id2 = int(world2.get("epoch_id", 1) or 1)
        
        # Create expedition run (second time, same seed)
        run_id2 = "run_1"  # Same run_id
        run2 = start_run(
            player_id=player_id,
            epoch_id=epoch_id2,
            tick=tick2,
            run_id=run_id2,
            mission_id=mission_id,
            repo_root=repo_root
        )
        
        # Resolve with same choice "A"
        result2 = resolve_run(
            run2,
            choice="A",
            tick=tick2,
            stat_mod=0,
            loot_mult=1.0,
            workdir=str(workdir),
            repo_root=repo_root
        )
        
        # Results must be identical (deterministic)
        assert result1.get("roll") == result2.get("roll"), "Roll must be deterministic"
        assert result1.get("band") == result2.get("band"), "Band must be deterministic"
        assert result1.get("loot") == result2.get("loot"), "Loot must be deterministic"
        assert result1.get("items") == result2.get("items"), "Items must be deterministic"
        assert result1.get("outcome") == result2.get("outcome"), "Outcome must be deterministic"

def test_expedition_different_choices_different_results():
    """Test that different choices produce different results."""
    from game.mvp.expedition_engine import start_run, resolve_run
    
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = Path(tmpdir)
        repo_root = Path(__file__).resolve().parents[1]
        
        player_id = "p1"
        epoch_id = 1
        tick = 100
        run_id = "run_1"
        mission_id = "beta"
        
        run = start_run(
            player_id=player_id,
            epoch_id=epoch_id,
            tick=tick,
            run_id=run_id,
            mission_id=mission_id,
            repo_root=repo_root
        )
        
        # Resolve with choice "A"
        result_a = resolve_run(
            run,
            choice="A",
            tick=tick,
            stat_mod=0,
            loot_mult=1.0,
            workdir=str(workdir),
            repo_root=repo_root
        )
        
        # Resolve with choice "B" (different choice)
        result_b = resolve_run(
            run,
            choice="B",
            tick=tick,
            stat_mod=0,
            loot_mult=1.0,
            workdir=str(workdir),
            repo_root=repo_root
        )
        
        # Results should be different (different choices)
        # At least roll or outcome should differ
        assert (
            result_a.get("roll") != result_b.get("roll") or
            result_a.get("band") != result_b.get("band") or
            result_a.get("outcome") != result_b.get("outcome")
        ), "Different choices should produce different results"
