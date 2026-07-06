"""KROK 52: Test that season rewards claim is idempotent."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.season_v1 import apply_season_rewards, _load_season_state, _load_season_ruleset, _write_json_atomic


def test_season_rewards_claim_idempotent(tmp_path: Path):
    """Test that claiming season rewards twice returns the same result without applying twice."""
    wd = tmp_path / "workdir"
    
    # Initialize world with short season
    init_workdir(str(wd), seed=1, season_length_ticks=10)
    
    # Create contract.json
    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")
    
    # Register player
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 5, "y": 5}, client_request_id="test_season_register")
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Give player resources to be in top
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    player_vid = None
    for vid, v in villages.items():
        if v.get("owner_id") == "p1":
            player_vid = vid
            break
    assert player_vid is not None, "Player village should exist"
    
    player_v = villages[player_vid]
    player_v["resources"] = {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}
    villages_doc["villages"] = villages
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    
    # Manually set season to ENDED for testing
    season_state = _load_season_state(str(wd))
    season_state["phase"] = "ENDED"
    season_state["end_tick"] = 10
    season_state["end_reason"] = "test"
    season_state["winners"] = [{"player_id": "p1", "score": 1000}]
    
    # Write season state
    _write_json_atomic(Path(wd) / "season_state.json", season_state)
    
    # Set reward params in ruleset
    season_rules = _load_season_ruleset(str(wd))
    season_rules["reward_params"] = [
        {
            "id": "winner_reward",
            "target": "winner",
            "amount": {"wood": 100, "clay": 100, "iron": 50, "food": 50},
        }
    ]
    _write_json_atomic(Path(wd) / "season_ruleset.json", season_rules)
    
    # Check season has ended
    season_state = _load_season_state(str(wd))
    phase = str(season_state.get("phase") or "ACTIVE")
    assert phase == "ENDED", f"Season should be ended (got {phase})"
    
    # First claim
    result1 = apply_season_rewards(str(wd))
    assert result1.get("ok"), f"First claim should succeed: {result1}"
    rewards1 = result1.get("rewards", {})
    p1_reward1 = rewards1.get("p1", {})
    
    # Second claim (idempotent)
    result2 = apply_season_rewards(str(wd))
    assert result2.get("ok"), f"Second claim should succeed: {result2}"
    rewards2 = result2.get("rewards", {})
    p1_reward2 = rewards2.get("p1", {})
    
    # Rewards should be the same (idempotent)
    assert p1_reward1 == p1_reward2, f"Second claim should return same reward ({p1_reward1} vs {p1_reward2})"
    
    # Check that already_claimed flag is set
    already_claimed = result2.get("already_claimed", {})
    assert already_claimed.get("p1", False), "p1 should be marked as already_claimed"
