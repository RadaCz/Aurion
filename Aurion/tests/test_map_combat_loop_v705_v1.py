"""v706 — map combat loop: village raid uses quick/raid, map points at target deck."""

from __future__ import annotations

from pathlib import Path

from game.mvp.map_guidance import apply_target_deck_map_guidance
from game.mvp.player_flow_v1 import build_player_flow


ROOT = Path(__file__).resolve().parents[1]
WORLD_JS = ROOT / "aurion_web" / "js" / "world.js"


def test_do_raid_delegates_to_attack_npc_not_dungeon_command():
    src = WORLD_JS.read_text(encoding="utf-8")
    start = src.index("async function doRaid")
    end = src.index("async function pollRaidResult", start)
    body = src[start:end]
    assert "DUNGEON_RAID" not in body
    assert "doAttackNpc" in body


def test_map_mission_banner_wired():
    src = WORLD_JS.read_text(encoding="utf-8")
    assert "map-mission-banner" in src
    assert "recommendedMapTarget" in src
    assert "renderMapMissionBanner" in src


def test_apply_target_deck_map_guidance_points_at_npc():
    deck = [{
        "id": "npc_camp_5_0", "kind": "npc_camp", "action_kind": "scout",
        "headline": "Slabý NPC camp · scoutni nejdřív",
        "tile": {"x": 5, "y": 0},
        "action": {"api": "/api/game/quick/scout", "payload": {"x": 5, "y": 0}},
    }]
    mg = apply_target_deck_map_guidance(
        {"schema": "map_guidance_v1", "recommended_target": {"kind": "expedition", "tile": {"x": 1, "y": 0}}},
        target_deck=deck,
        first_combat_done=False,
    )
    rt = mg.get("recommended_target") or {}
    assert rt.get("tile") == {"x": 5, "y": 0}
    assert rt.get("action_kind") == "scout"


def test_attack_modal_has_intel_and_first_raid_hint():
    src = (ROOT / "aurion_web" / "js" / "combat.js").read_text(encoding="utf-8")
    assert "attack-target-intel" in src
    assert "first-raid-hint" in src
    assert "prepareRaidSquad" in src
    assert "interceptScoutFlowAction" in src


def test_app_wires_scout_intercept():
    src = (ROOT / "aurion_web" / "js" / "app.js").read_text(encoding="utf-8")
    assert "interceptScoutFlowAction" in src
    assert "scoutReadyRaid" in src or "map.scoutReadyRaid" in src


def test_do_scout_refreshes_status_after_success():
    src = WORLD_JS.read_text(encoding="utf-8")
    start = src.index("async function doScout")
    end = src.index("async function doTravel", start)
    body = src[start:end]
    assert "await refresh(true)" in body
    assert "scoutReadyRaid" in body


def test_flow_primary_action_ssot():
    shell = (ROOT / "aurion_web" / "js" / "shell.js").read_text(encoding="utf-8")
    chip = (ROOT / "aurion_web" / "js" / "next_action_chip.js").read_text(encoding="utf-8")
    task = (ROOT / "aurion_web" / "js" / "taskmaster_dock.js").read_text(encoding="utf-8")
    assert "function flowPrimaryAction" in shell
    assert "window.flowPrimaryAction=flowPrimaryAction" in shell
    assert "flowPrimaryAction" in chip
    assert "flowPrimaryAction" in task
    assert "a.primary||a.recommended" in shell.split("function flowPrimaryAction")[1][:400]


def test_npc_win_quest_prioritizes_scout_action():
    deck = [{
        "action_kind": "scout", "headline": "Scout NPC",
        "tile": {"x": 5, "y": 0},
        "action": {"api": "/api/game/quick/scout", "payload": {"x": 5, "y": 0}},
    }]
    pf = build_player_flow({
        "tick": 20, "village_id": "v1",
        "village": {"buildings": {"barracks": 1, "farm": 1}, "resources": {"wood": 200, "clay": 200, "iron": 200, "food": 200}},
        "troops": {"militia": 6},
        "queues": {"build": [], "train": []},
        "economy_pressure": [],
        "player_feed": [],
        "target_deck": deck,
        "quest_rail": {"active_id": "t2_npc_win", "label": "Win vs NPC", "first_combat_done": False},
    }, player_id="p1")
    top = pf["available_actions"][0]
    assert top["id"] == "target_scout"
    assert top.get("primary") is True
