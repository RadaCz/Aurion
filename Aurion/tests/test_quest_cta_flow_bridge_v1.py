"""Quest modal CTAs must route through player_flow, not dead tabs."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTS = ROOT / "aurion_web" / "js" / "quests.js"


def test_quest_cta_prefers_flow_primary_action():
    src = QUESTS.read_text(encoding="utf-8")
    assert "flowPrimaryAction" in src
    assert "doFlowAction(primary)" in src


def test_quest_cta_routes_market_and_gear():
    src = QUESTS.read_text(encoding="utf-8")
    assert "openMarketModal" in src
    assert "openGearFlowAction" in src
    assert "dungeonSuggestionAction" in src


def test_quest_cta_does_not_only_switch_tab_for_attack():
    src = QUESTS.read_text(encoding="utf-8")
    block = src.split("function questCta")[1].split("async function claimQuest")[0]
    assert "map:attack:npc:safe" in block
    assert "doFlowAction(flowAct)" in block
