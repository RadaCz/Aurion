"""Tests for Tutorial Questline v2."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.quests_v1 import compute_player_quests, _load_quest_defs


def test_load_tutorial_questline():
    """Test loading tutorial questline."""
    qdefs = _load_quest_defs(questline="tutorial_v2")
    assert len(qdefs) > 0
    # Check that all quests have t2_ prefix
    for q in qdefs:
        qid = str(q.get("id") or "")
        assert qid.startswith("t2_"), f"Quest {qid} should start with t2_"
        assert "complete_when" in q
        assert "reward" in q
        assert "cta" in q


def test_tutorial_questline_deterministic(tmp_path):
    """Test that tutorial questline output is deterministic."""
    workdir = str(tmp_path)
    
    # Create minimal world state
    world = {
        "schema": "world_v0",
        "tick": 100,
        "stats": {
            "keys_minted_total": 0,
            "dd_expeditions_completed_total": 0,
        },
        "season": {"season_id": "S1"},
    }
    (tmp_path / "world.json").write_text(json.dumps(world), encoding="utf-8")
    
    # Create minimal player state
    players = {
        "schema": "players_v0",
        "players": {
            "p1": {
                "name": "Test Player",
                "claimed_quests": [],
            }
        }
    }
    (tmp_path / "players.json").write_text(json.dumps(players), encoding="utf-8")
    
    villages = {
        "schema": "villages_v0",
        "villages": {}
    }
    (tmp_path / "villages.json").write_text(json.dumps(villages), encoding="utf-8")
    
    player_stats = {
        "schema": "player_stats_v0",
        "players": {
            "p1": {
                "npc_tier1_wins": 0,
            }
        }
    }
    (tmp_path / "player_stats.json").write_text(json.dumps(player_stats), encoding="utf-8")
    
    market = {
        "schema": "market_v0",
        "seq": 1,
        "offers": {}
    }
    (tmp_path / "market.json").write_text(json.dumps(market), encoding="utf-8")
    
    alliances = {
        "schema": "alliances_v0",
        "alliances": {},
        "member_of": {}
    }
    (tmp_path / "alliances.json").write_text(json.dumps(alliances), encoding="utf-8")
    
    expeditions = {
        "schema": "expeditions_v1",
        "items": []
    }
    (tmp_path / "expeditions.json").write_text(json.dumps(expeditions), encoding="utf-8")
    
    daily_rewards = {
        "schema": "daily_rewards_v1",
        "claims": {}
    }
    (tmp_path / "daily_rewards.json").write_text(json.dumps(daily_rewards), encoding="utf-8")
    
    alliance_wars = {
        "schema": "alliance_wars_v1",
        "wars": {}
    }
    (tmp_path / "alliance_wars.json").write_text(json.dumps(alliance_wars), encoding="utf-8")
    
    # Create empty activity_events.jsonl
    (tmp_path / "activity_events.jsonl").write_text("", encoding="utf-8")
    
    # Compute quests twice - should be identical
    result1 = compute_player_quests(workdir, player_id="p1", questline="tutorial_v2")
    result2 = compute_player_quests(workdir, player_id="p1", questline="tutorial_v2")
    
    assert result1["ok"] == result2["ok"]
    assert result1["questline_id"] == "tutorial_v2"
    assert result2["questline_id"] == "tutorial_v2"
    assert len(result1["quests"]) == len(result2["quests"])
    
    # Check that quest IDs are deterministic
    qids1 = [q["id"] for q in result1["quests"]]
    qids2 = [q["id"] for q in result2["quests"]]
    assert qids1 == qids2


def test_new_completion_types_progress(tmp_path):
    """Test that new completion types return progress fields."""
    workdir = str(tmp_path)
    
    # Create world with stats
    world = {
        "schema": "world_v0",
        "tick": 100,
        "stats": {
            "keys_minted_total": 5,
            "dd_expeditions_completed_total": 2,
        },
        "season": {"season_id": "S1"},
    }
    (tmp_path / "world.json").write_text(json.dumps(world), encoding="utf-8")
    
    players = {
        "schema": "players_v0",
        "players": {
            "p1": {
                "name": "Test Player",
                "claimed_quests": ["t2_found_village"],
            }
        }
    }
    (tmp_path / "players.json").write_text(json.dumps(players), encoding="utf-8")
    
    villages = {
        "schema": "villages_v0",
        "villages": {
            "v0": {
                "owner_id": "p1",
                "buildings": {},
                "troops": {},
            }
        }
    }
    (tmp_path / "villages.json").write_text(json.dumps(villages), encoding="utf-8")
    
    player_stats = {
        "schema": "player_stats_v0",
        "players": {
            "p1": {
                "npc_tier1_wins": 0,
            }
        }
    }
    (tmp_path / "player_stats.json").write_text(json.dumps(player_stats), encoding="utf-8")
    
    market = {
        "schema": "market_v0",
        "seq": 1,
        "offers": {}
    }
    (tmp_path / "market.json").write_text(json.dumps(market), encoding="utf-8")
    
    alliances = {
        "schema": "alliances_v0",
        "alliances": {},
        "member_of": {}
    }
    (tmp_path / "alliances.json").write_text(json.dumps(alliances), encoding="utf-8")
    
    expeditions = {
        "schema": "expeditions_v1",
        "items": []
    }
    (tmp_path / "expeditions.json").write_text(json.dumps(expeditions), encoding="utf-8")
    
    daily_rewards = {
        "schema": "daily_rewards_v1",
        "claims": {
            "p1:42": {
                "tick": 100,
                "reward": {"wood": 40, "clay": 40},
            }
        }
    }
    (tmp_path / "daily_rewards.json").write_text(json.dumps(daily_rewards), encoding="utf-8")
    
    alliance_wars = {
        "schema": "alliance_wars_v1",
        "wars": {}
    }
    (tmp_path / "alliance_wars.json").write_text(json.dumps(alliance_wars), encoding="utf-8")
    
    (tmp_path / "activity_events.jsonl").write_text("", encoding="utf-8")

    
    # Create minimal reports for new gear-loop completion types
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    salvage_rep = {
        "schema": "salvage_report_v1",
        "player_id": "p1",
        "hero_id": "h1",
        "item_id": "i1",
        "item_key": "gear_1",
        "rarity": "uncommon",
        "rarity_token": "uncommon_shard",
        "rarity_shards": 2,
        "tick": 100,
    }
    (reports_dir / "salvage_i1.json").write_text(json.dumps(salvage_rep), encoding="utf-8")

    recipe_rep = {
        "schema": "hero_shard_recipe_report_v1",
        "ok": True,
        "tick": 100,
        "player_id": "p1",
        "hero_id": "h1",
        "rarity": "uncommon",
        "burned": {"token": "uncommon_shard", "qty": 10},
        "minted": {"item_id": "i2", "key": "gear_2", "slot": "weapon", "rarity": "uncommon", "rng_stats": {}},
        "seed": "seed",
    }
    (reports_dir / "hero_shard_recipe_i2.json").write_text(json.dumps(recipe_rep), encoding="utf-8")

    result = compute_player_quests(workdir, player_id="p1", questline="tutorial_v2")
    
    assert result["ok"]
    assert result["questline_id"] == "tutorial_v2"
    
    # Find quests with new completion types
    keys_quest = next((q for q in result["quests"] if q["id"] == "t2_keys_minted"), None)
    if keys_quest:
        assert "progress" in keys_quest
        assert keys_quest["progress"]["have"] == 5
        assert keys_quest["progress"]["need"] == 1
    
    claimed_quest = next((q for q in result["quests"] if q["id"] == "t2_claim_quest_reward"), None)
    if claimed_quest:
        assert "progress" in claimed_quest
        assert claimed_quest["progress"]["have"] == 1  # One quest claimed
        assert claimed_quest["progress"]["need"] == 1
    
    daily_quest = next((q for q in result["quests"] if q["id"] == "t2_claim_daily"), None)
    if daily_quest:
        assert "progress" in daily_quest
        assert daily_quest["progress"]["have"] == 1  # One daily claim
        assert daily_quest["progress"]["need"] == 1

    salvage_quest = next((q for q in result["quests"] if q["id"] == "t2_salvage_hero_gear"), None)
    if salvage_quest:
        assert "progress" in salvage_quest
        assert salvage_quest["progress"]["have"] == 1
        assert salvage_quest["progress"]["need"] == 1

    craft_quest = next((q for q in result["quests"] if q["id"] == "t2_craft_from_shards"), None)
    if craft_quest:
        assert "progress" in craft_quest
        assert craft_quest["progress"]["have"] == 1
        assert craft_quest["progress"]["need"] == 1



def test_default_behavior_unchanged(tmp_path):
    """Test that default behavior (no questline param) still works."""
    workdir = str(tmp_path)
    
    # Create minimal world state
    world = {
        "schema": "world_v0",
        "tick": 100,
        "stats": {},
        "season": {"season_id": "S1"},
    }
    (tmp_path / "world.json").write_text(json.dumps(world), encoding="utf-8")
    
    players = {
        "schema": "players_v0",
        "players": {
            "p1": {
                "name": "Test Player",
                "claimed_quests": [],
            }
        }
    }
    (tmp_path / "players.json").write_text(json.dumps(players), encoding="utf-8")
    
    villages = {
        "schema": "villages_v0",
        "villages": {}
    }
    (tmp_path / "villages.json").write_text(json.dumps(villages), encoding="utf-8")
    
    player_stats = {
        "schema": "player_stats_v0",
        "players": {}
    }
    (tmp_path / "player_stats.json").write_text(json.dumps(player_stats), encoding="utf-8")
    
    market = {
        "schema": "market_v0",
        "seq": 1,
        "offers": {}
    }
    (tmp_path / "market.json").write_text(json.dumps(market), encoding="utf-8")
    
    alliances = {
        "schema": "alliances_v0",
        "alliances": {},
        "member_of": {}
    }
    (tmp_path / "alliances.json").write_text(json.dumps(alliances), encoding="utf-8")
    
    expeditions = {
        "schema": "expeditions_v1",
        "items": []
    }
    (tmp_path / "expeditions.json").write_text(json.dumps(expeditions), encoding="utf-8")
    
    daily_rewards = {
        "schema": "daily_rewards_v1",
        "claims": {}
    }
    (tmp_path / "daily_rewards.json").write_text(json.dumps(daily_rewards), encoding="utf-8")
    
    alliance_wars = {
        "schema": "alliance_wars_v1",
        "wars": {}
    }
    (tmp_path / "alliance_wars.json").write_text(json.dumps(alliance_wars), encoding="utf-8")
    
    (tmp_path / "activity_events.jsonl").write_text("", encoding="utf-8")
    
    # Default behavior (no questline param) should load open_beta_v1
    result = compute_player_quests(workdir, player_id="p1")
    
    assert result["ok"]
    # Should not have questline_id (back-compat)
    assert "questline_id" not in result or result.get("questline_id") is None
    
    # Should have quests from open_beta_v1
    assert len(result["quests"]) > 0
    # Check that quests are from open_beta_v1 (q1_, q2_, qB prefixes)
    qids = [q["id"] for q in result["quests"]]
    assert any(qid.startswith("q1_") or qid.startswith("q2_") or qid.startswith("qB") for qid in qids)
