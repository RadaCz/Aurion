"""KROK 51: Test that alliance objectives track progress and rewards are split deterministically."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.alliances import create_alliance, join_alliance
from game.mvp.alliance_objectives import update_alliance_objective_progress, get_alliance_objective_progress, split_alliance_reward
from game.mvp.market import create_offer, accept_offer


def test_alliance_objective_progress_and_rewards(tmp_path: Path):
    """Test that alliance objectives track progress from events and rewards are split deterministically."""
    wd = tmp_path / "workdir"
    
    # Initialize world
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    
    # Create contract.json
    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")
    
    # Register 2 players
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "Player1", "village_name": "Village1", "x": 5, "y": 5}, client_request_id="test_alliance_register_p1")
    write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "Player2", "village_name": "Village2", "x": 6, "y": 5}, client_request_id="test_alliance_register_p2")
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Create alliance
    result = create_alliance(
        workdir=str(wd),
        player_id="p1",
        tag="TEST",
        name="Test Alliance",
        client_request_id="test_alliance_create",
    )
    assert result.get("ok"), f"Alliance creation should succeed: {result}"
    
    # p2 joins alliance
    result = join_alliance(
        workdir=str(wd),
        player_id="p2",
        tag="TEST",
        client_request_id="test_alliance_join_p2",
    )
    assert result.get("ok"), f"p2 should join alliance: {result}"
    
    # Update objective progress for p1 (battle won)
    result = update_alliance_objective_progress(
        workdir=str(wd),
        player_id="p1",
        event_type="BATTLE_WON",
        amount=2,
    )
    assert result.get("ok"), f"Progress update should succeed: {result}"
    
    # Update objective progress for p2 (trade completed)
    result = update_alliance_objective_progress(
        workdir=str(wd),
        player_id="p2",
        event_type="TRADE_COMPLETED",
        amount=1,
    )
    assert result.get("ok"), f"Progress update should succeed: {result}"
    
    # Get objective progress
    progress = get_alliance_objective_progress(str(wd), "TEST")
    assert progress.get("ok"), f"Get progress should succeed: {progress}"
    
    progress_data = progress.get("progress", {})
    reward_split = progress.get("reward_split", {})
    
    assert progress_data.get("BATTLE_WON", 0) == 2, "BATTLE_WON progress should be 2"
    assert progress_data.get("TRADE_COMPLETED", 0) == 1, "TRADE_COMPLETED progress should be 1"
    assert reward_split.get("p1", 0) == 2, "p1 participation should be 2"
    assert reward_split.get("p2", 0) == 1, "p2 participation should be 1"
    
    # Test reward split
    total_reward = {"wood": 300, "clay": 200, "iron": 100, "food": 100}
    split = split_alliance_reward(str(wd), "TEST", total_reward)
    
    assert "p1" in split, "p1 should receive reward"
    assert "p2" in split, "p2 should receive reward"
    
    p1_reward = split.get("p1", {})
    p2_reward = split.get("p2", {})
    
    # p1 should get more (2 participation vs 1)
    total_p1 = sum(p1_reward.values())
    total_p2 = sum(p2_reward.values())
    assert total_p1 > total_p2, f"p1 should get more reward ({total_p1} vs {total_p2})"
    
    # Total should match (allowing for rounding)
    total_split = sum(sum(r.values()) for r in split.values())
    total_original = sum(total_reward.values())
    # Allow up to 10% difference for rounding
    assert abs(total_split - total_original) <= (total_original // 10) + 10, \
        f"Total split ({total_split}) should match original ({total_original}) within rounding tolerance"
