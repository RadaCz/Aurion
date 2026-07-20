"""CONTRACT std. — an active quest must always offer a drivable action.

This guard exists because of a whole class of holes found on 2026-07-20, all with
one shape: **the action writes to one store, the quest condition reads another.**
Three of the fifteen live quests were broken this way (see PROGRESSION_INTEGRITY.md
"The write↔read map"):

    t2_dd_expedition  counted only the DD `node_id` shape; the Expedition Hall
                      writes `expedition_key`/`owner_id` items
    t2_arm_villager   the rail sent EQUIP_GEAR (hero stash); GEAR_EQUIPPED counts
                      `village.militia_gear`, which EQUIP_VILLAGERS fills
    t2_research       RESEARCH_START {tech_id} writes the legacy player-scoped
                      store; RESEARCH_COMPLETED read `village.research_done`

None of them was visible in code review. But from the outside all three looked
IDENTICAL: the rail parked on the quest, offering only a `guide_*` entry (which
carries `api: None` and therefore cannot be executed) plus unrelated fallbacks,
and the run never advanced — 173 steps on one, 312 on another, 38 on a third.

So the symptom is cheap to detect even when the cause is not: if a quest is active
and the flow's only options are guidance and unrelated fallbacks, the player is
stuck no matter which store is at fault.

First attempt at this guard asserted only "some executable action exists". Replayed
against `player_flow_v1` at dc7c3a0 (before today's fixes) it came out GREEN — because
the unrelated `build_farm` / `train_militia_3` fallbacks are executable. That is exactly
the state a stuck player was in, so the guard was worthless. Proof kept here so nobody
weakens it back.

Pin: for every quest in the live chain, the action a client would FOLLOW (first
primary/recommended, else first enabled) must be the one wired for THAT quest — not a
generic fallback. The mapping below must stay complete: a new quest with no entry fails.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from game.mvp.player_flow_v1 import build_player_flow

REPO = pathlib.Path(__file__).resolve().parents[1]
QUESTLINE = REPO / "game" / "content" / "quests" / "tutorial_questline_vs1.json"

# Quests the engine completes without a player action, or that a generic branch covers.
ENGINE_DRIVEN = {"t2_found_village"}
AUTO_ON_STATE = {"t2_threat_noticed"}

# Out of scope, honestly: the combat rail picks its action from a phase state machine
# (`ready_to_raid` etc. in player_flow_v1) fed by map_guidance + target_deck, not from a
# surface this test can state in a couple of lines. Faking a fixture until it went green
# would turn this guard into a lie about coverage, which is the failure mode it exists to
# prevent. They are covered end-to-end by the autoplayer corridor run instead.
PHASE_DRIVEN = {"t2_scout_target", "t2_npc_win"}

# The state each quest needs before its own action can appear. Deliberately minimal:
# this is "the quest's own precondition", not a full save game.
PRECONDITIONS = {
    "t2_arm_villager": {"items_fungible": {"unitgear/spear_t1": 5}},
    "t2_research": {"research_surface": {"tree": [
        {"research_key": "sharper_blades", "status": "available", "name": "Sharper Blades"}]}},
    "t2_dd_expedition": {"hero": {"registered": True, "id": "hero_p1"}},
    "t2_scout_target": {"target_deck": [
        {"kind": "npc_camp", "tile": {"x": 5, "y": 0}, "label": "NPC camp"}]},
    "t2_npc_win": {"target_deck": [
        {"kind": "npc_camp", "tile": {"x": 5, "y": 0}, "label": "NPC camp"}]},
    "t2_create_market_offer": {"market_suggestion": {
        "player_create": {"give": {"wood": 20}, "get": {"clay": 12}}}},
    "t2_accept_market_offer": {"market_suggestion": {
        "npc_give": {"clay": 12}, "npc_want": {"wood": 20}, "offer_id": "o1"}},
    # Dungeon loop (restored 2026-07-20). Intel present -> the door (and, with
    # unitgear stock in reserve, gearing up first). The no-intel sub-state
    # (dungeon_scan_suggestion -> scout_dungeon) is exercised separately below.
    "t2_spend_dungeon_key": {"dungeon_suggestion": {"x": 6, "y": 0}},
    "t2_complete_dungeon_run": {"dungeon_suggestion": {"x": 6, "y": 0}},
    "t2_salvage_hero_gear": {"salvage_suggestion": {
        "hero_id": "hero_p1", "item_id": "x1", "label": "Salvage Rusty Blade"}},
    "t2_craft_from_shards": {"craft_suggestion": {
        "hero_id": "hero_p1", "rarity": "common",
        "label": "Forge common gear from shards", "have": 10, "need": 10}},
}


def _status(qid: str, cta: str) -> dict:
    # A build quest is only meaningful while its building is still missing; leaving it
    # at level 1 made the flow correctly offer nothing and the guard blame the product.
    buildings = {"farm": 1, "lumberyard": 1, "clay_pit": 1, "iron_mine": 1,
                 "warehouse": 1, "barracks": 1, "workshop": 1, "lab": 1, "market": 1}
    if qid.startswith("t2_build_"):
        buildings[qid[len("t2_build_"):]] = 0
    st = {
        "village_id": "v1",
        "village": {
            "id": "v1", "x": 0, "y": 0,
            "buildings": buildings,
            "troops": {"militia": 10, "scout": 1},
            "resources": {"wood": 900, "clay": 900, "iron": 900, "food": 900},
        },
        "queues": {"build": [], "train": []},
        "quest_rail": {"active_id": qid, "label": qid, "cta": {"action": cta},
                       "first_combat_done": True, "claimable": []},
        "economy_pressure": [], "player_feed": [], "target_deck": [], "world_progress": {},
    }
    st.update(PRECONDITIONS.get(qid) or {})
    return st


def _live_quests() -> list:
    doc = json.loads(QUESTLINE.read_text(encoding="utf-8"))
    return doc["questlines"]["tutorial_vs1"]["quests"]


# What each live quest's own action is called. Generic fallbacks (build_farm,
# train_militia_3, train_scout_1) are NOT acceptable answers for a quest that asks
# for something else — that indistinguishability is what hid three holes today.
EXPECTED_ACTION = {
    "t2_build_farm": {"build_farm"},
    "t2_build_barracks": {"build_barracks"},
    "t2_train_militia": {"train_militia_3", "train_militia_5"},
    "t2_train_scout": {"train_scout_1"},
    "t2_build_workshop": {"build_workshop"},
    "t2_dd_expedition": {"expedition_send", "expedition_start", "expedition_choose",
                         "awaken_commander"},
    "t2_arm_villager": {"equip_villagers"},
    "t2_research": {"research_start"},
    "t2_build_market": {"build_market"},
    "t2_create_market_offer": {"market_create_suggested"},
    "t2_accept_market_offer": {"market_accept_npc"},
    # Dungeon loop: entering advances spend_key (entry burns the key) and, room
    # by room, complete_run; dungeon_gear_up is the rail's arm-first step when
    # spear stock is in reserve; scout_dungeon is the no-intel scan step.
    "t2_spend_dungeon_key": {"dungeon_enter", "dungeon_gear_up", "scout_dungeon"},
    "t2_complete_dungeon_run": {"dungeon_enter", "dungeon_gear_up", "scout_dungeon"},
    "t2_salvage_hero_gear": {"salvage_item"},
    "t2_craft_from_shards": {"craft_shards"},
}


def _drivable(actions: list) -> list:
    """Actions a client can actually execute. guide_* carry api=None by design."""
    return [a for a in actions
            if isinstance(a, dict)
            and a.get("api")
            and a.get("enabled") is not False
            and not str(a.get("id") or "").startswith("guide_")]


def _selected(actions: list) -> dict:
    """What a client/bot follows: first primary/recommended, else first enabled."""
    pick = next((a for a in _drivable(actions)
                 if a.get("primary") or a.get("recommended")), None)
    return pick or (_drivable(actions) or [{}])[0]


@pytest.mark.parametrize("quest", [q for q in _live_quests()
                                   if q["id"] not in ENGINE_DRIVEN
                                   and q["id"] not in AUTO_ON_STATE
                                   and q["id"] not in PHASE_DRIVEN],
                         ids=lambda q: q["id"])
def test_active_quest_offers_something_executable_v1(quest) -> None:
    qid = str(quest["id"])
    cta = str(((quest.get("cta") or {}).get("action")) or "")
    actions = build_player_flow(_status(qid, cta), player_id="p1").get("available_actions") or []
    drivable = _drivable(actions)
    offered = [a.get("id") for a in actions]

    assert drivable, (
        f"CONTRACT FAIL: quest {qid} is active and the flow offers NOTHING executable — "
        f"only {offered}. A guide_* entry has api=None, so a guided player (and the "
        f"autoplayer) is parked here forever."
    )
    assert qid in EXPECTED_ACTION, (
        f"{qid} joined the live chain with no entry in EXPECTED_ACTION — add the action "
        f"that satisfies it (or the quest has none, which is the bug this guard exists for)."
    )
    picked = str(_selected(actions).get("id") or "")
    assert picked in EXPECTED_ACTION[qid], (
        f"CONTRACT FAIL: a client following the rail on {qid} would pick {picked!r}, which "
        f"does not advance that quest. Expected one of {sorted(EXPECTED_ACTION[qid])}. "
        f"offered={offered}. This is the signature of the write/read class: the action is "
        f"missing, or it writes a different store than the condition reads. "
        f"See PROGRESSION_INTEGRITY.md."
    )


def test_guidance_only_is_never_the_whole_board_v1() -> None:
    """Aggregate view: no live quest may be guidance-only."""
    stuck = []
    for q in _live_quests():
        qid = str(q["id"])
        if qid in ENGINE_DRIVEN or qid in AUTO_ON_STATE or qid in PHASE_DRIVEN:
            continue
        cta = str(((q.get("cta") or {}).get("action")) or "")
        actions = build_player_flow(_status(qid, cta), player_id="p1").get("available_actions") or []
        picked = str(_selected(actions).get("id") or "")
        if not _drivable(actions) or picked not in EXPECTED_ACTION.get(qid, set()):
            stuck.append((qid, picked))
    assert not stuck, (
        f"CONTRACT FAIL: on these live quests the rail leads somewhere that does not "
        f"advance them (quest, what a client would pick): {stuck}. Every one of today's "
        f"walls looked exactly like this from outside."
    )
