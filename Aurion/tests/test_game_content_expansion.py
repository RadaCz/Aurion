"""Test game content expansion (PvE tier scaling, rewards tables)."""

import json
from pathlib import Path

import pytest


def test_pve_state_machine_has_tier_scaling():
    """Test that state_machine_v1.json has tier scaling configuration."""
    repo_root = Path(__file__).resolve().parents[1]
    state_machine_path = repo_root / "game" / "pve" / "state_machine_v1.json"
    
    assert state_machine_path.exists(), "state_machine_v1.json should exist"
    
    with open(state_machine_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    assert "tier_scaling" in data, "state_machine_v1.json should have tier_scaling"
    tier_scaling = data["tier_scaling"]
    
    # Check all tiers exist
    for tier in ["t1", "t2", "t3"]:
        assert tier in tier_scaling, f"tier_scaling should have {tier}"
        tier_data = tier_scaling[tier]
        assert "base_difficulty" in tier_data
        assert "node_count_multiplier" in tier_data
        assert "reward_multiplier" in tier_data
        assert "risk_distribution" in tier_data
        
        # Check risk distribution sums to 1.0
        risk_dist = tier_data["risk_distribution"]
        total = sum(risk_dist.values())
        assert abs(total - 1.0) < 0.01, f"Risk distribution for {tier} should sum to 1.0"


def test_rewards_v1_exists_and_valid():
    """Test that rewards_v1.json exists and is valid."""
    repo_root = Path(__file__).resolve().parents[1]
    rewards_path = repo_root / "game" / "mvp" / "rewards_v1.json"
    
    assert rewards_path.exists(), "rewards_v1.json should exist"
    
    with open(rewards_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    assert data.get("schema") == "rewards_v1", "Schema should be rewards_v1"
    assert "risk_tiers" in data, "Should have risk_tiers"
    
    # Check all risk levels exist
    for risk in ["low", "medium", "high", "extreme"]:
        assert risk in data["risk_tiers"], f"Should have {risk} tier"
        tier_data = data["risk_tiers"][risk]
        assert "resources" in tier_data
        assert "items" in tier_data
        assert "experience" in tier_data
