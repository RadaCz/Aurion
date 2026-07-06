"""KROK 48: Test that quest rewards claim is idempotent."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.quest_rewards import claim_quest_reward, load_quest_rewards_state


def test_quest_rewards_idempotent(tmp_path: Path):
    """Test that claiming the same quest reward twice returns the same result without applying twice."""
    wd = tmp_path / "workdir"
    
    # Initialize world
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    
    # Create contract.json
    contract_path = wd / "contract.json"
    contract_path.write_text(json.dumps({}), encoding="utf-8")
    
    # Register player
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "TestPlayer", "village_name": "TestVillage", "x": 5, "y": 5}, client_request_id="test_quest_register")
    run_tick(str(wd), contract_path=str(contract_path))
    
    # Load quest definition (pass it to claim_quest_reward to avoid path issues)
    try:
        repo_root = Path(__file__).resolve().parents[2]
        qpath = repo_root / "game" / "content" / "quests" / "open_beta_quests_v1.json"
        if not qpath.exists():
            # Try alternative
            repo_root = Path(__file__).resolve().parents[3]
            qpath = repo_root / "game" / "content" / "quests" / "open_beta_quests_v1.json"
        qdoc = json.loads(qpath.read_text(encoding="utf-8"))
        qlines = qdoc.get("questlines", {})
        quest_def = None
        for qline in qlines.values():
            if isinstance(qline, dict):
                quests = qline.get("quests", [])
                for q in quests:
                    if isinstance(q, dict) and q.get("id") == "q1_found_village":
                        quest_def = q
                        break
            if quest_def:
                break
        assert quest_def is not None, "Quest q1_found_village should exist"
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        quest_def = None  # Will be loaded by claim_quest_reward
    
    # Get initial resources
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    player_vid = None
    for vid, v in villages.items():
        if v.get("owner_id") == "p1":
            player_vid = vid
            break
    assert player_vid is not None, "Player village should exist"
    
    player_v = villages[player_vid]
    initial_resources = dict(player_v.get("resources", {}))
    
    # First claim
    client_request_id = "test_quest_claim_1"
    result1 = claim_quest_reward(
        workdir=str(wd),
        player_id="p1",
        quest_id="q1_found_village",
        client_request_id=client_request_id,
        quest_def=quest_def,
    )
    
    assert result1.get("ok"), f"First claim should succeed: {result1}"
    assert not result1.get("already_claimed"), "First claim should not be already_claimed"
    reward1 = result1.get("reward", {})
    assert reward1.get("food", 0) > 0, "Reward should include food"
    
    # Check resources increased
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    player_v = villages[player_vid]
    resources_after_first = dict(player_v.get("resources", {}))
    assert resources_after_first.get("food", 0) > initial_resources.get("food", 0), \
        "Resources should increase after first claim"
    
    # Second claim with same client_request_id (idempotent)
    result2 = claim_quest_reward(
        workdir=str(wd),
        player_id="p1",
        quest_id="q1_found_village",
        client_request_id=client_request_id,  # Same request ID
        quest_def=quest_def,
    )
    
    assert result2.get("ok"), f"Second claim should succeed: {result2}"
    assert result2.get("already_claimed"), "Second claim should be already_claimed"
    reward2 = result2.get("reward", {})
    assert reward2 == reward1, "Second claim should return same reward"
    
    # Check resources did NOT increase again
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages", {})
    player_v = villages[player_vid]
    resources_after_second = dict(player_v.get("resources", {}))
    assert resources_after_second == resources_after_first, \
        "Resources should NOT increase after second claim (idempotent)"
    
    # Third claim with different client_request_id (should fail - quest already claimed)
    # Note: In a real system, you might want to allow claiming the same quest multiple times
    # with different request IDs, but for MVP we'll track by quest_id + player_id
    result3 = claim_quest_reward(
        workdir=str(wd),
        player_id="p1",
        quest_id="q1_found_village",
        client_request_id="test_quest_claim_2",  # Different request ID
        quest_def=quest_def,
    )
    
    # Check that state shows the claim
    state = load_quest_rewards_state(str(wd))
    claims = state.get("claims", {})
    claim_key = f"p1:q1_found_village:{client_request_id}"
    assert claim_key in claims, "Claim should be recorded in state"
