"""CONTRACT std. — every quest objective in the live chain is drivable from the flow.

Audit of player_flow_v1 against all 18 quests of the live questline
(tutorial_vs1), 2026-07-18. player_flow emits a one-click action for most
objectives (dungeon_enter, market_accept_npc, market_create_suggested,
salvage_item, craft_shards, train_scout_1/target_*, and a generic
`t2_build_*` branch), but THREE objectives had no drivable action at all —
the player was left with only the unrelated build/train fallback while the
rail asked for something else:

    t2_dd_expedition  (DD_EXPEDITION_COMPLETED)  -> no expedition action
    t2_arm_villager   (GEAR_EQUIPPED)            -> no equip action
    t2_research       (RESEARCH_COMPLETED)       -> no research action

Measured before the fix (build_player_flow with each quest active):
    t2_dd_expedition -> drivable=['train_militia_3', 'build_farm']
    t2_arm_villager  -> drivable=['train_militia_3', 'build_farm']
    t2_research      -> drivable=['train_militia_3', 'build_farm']
vs the covered controls:
    t2_spend_dungeon_key -> drivable=['dungeon_enter', ...]
    t2_salvage_hero_gear -> drivable=['salvage_item', ...]

This is what stalled the guided chain at t2_dd_expedition (140 autoplayer
steps, no progress) after the first-hour reorder.

Pin: with the objective's own data present, the flow offers an action that
advances THAT quest, and a client following the recommended action picks it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.player_flow_v1 import build_player_flow

REPO = Path(__file__).resolve().parents[1]


def _status(qid: str, cta: str, **extra) -> dict:
    st = {
        "village_id": "v1",
        "village": {
            "id": "v1", "x": 0, "y": 0,
            "buildings": {"farm": 1, "lumberyard": 1, "clay_pit": 1, "iron_mine": 1,
                          "warehouse": 1, "barracks": 1, "workshop": 1, "lab": 1},
            "troops": {"militia": 10, "scout": 1},
            "resources": {"wood": 900, "clay": 900, "iron": 900, "food": 900},
        },
        "queues": {"build": [], "train": []},
        "quest_rail": {"active_id": qid, "label": qid, "cta": {"action": cta},
                       "first_combat_done": True, "claimable": []},
        "economy_pressure": [], "player_feed": [], "target_deck": [], "world_progress": {},
    }
    st.update(extra)
    return st


def _selected(actions: list) -> dict:
    """What a client/bot follows: first primary/recommended, else first enabled."""
    pick = next((a for a in actions if isinstance(a, dict) and a.get("enabled") is not False
                 and a.get("api") and (a.get("primary") or a.get("recommended"))), None)
    if not pick:
        pick = next((a for a in actions if isinstance(a, dict) and a.get("enabled") is not False
                     and a.get("api")), None)
    return pick or {}


CASES = [
    # (quest id, cta, extra status data, expected action id)
    (
        "t2_arm_villager", "tab:army",
        {"inventory": {"schema": "inventory_v0", "equipped": {},
                       "stash": [{"id": "gear_axe_1", "type": "equipment",
                                  "slot": "weapon", "equipped": False, "name": "Iron Axe"}]}},
        "equip_gear",
    ),
    (
        "t2_research", "tab:village",
        {"research_surface": {"has_lab": True, "tree": [
            {"research_key": "sharper_blades", "status": "available", "name": "Sharper Blades"},
            {"research_key": "thicker_walls", "status": "locked", "name": "Thicker Walls"},
        ]}},
        "research_start",
    ),
]


@pytest.mark.parametrize("qid,cta,extra,expect", CASES)
def test_quest_objective_has_a_drivable_action_v1(qid, cta, extra, expect) -> None:
    pf = build_player_flow(_status(qid, cta, **extra), player_id="p1")
    actions = pf.get("available_actions") or []
    drivable = [a.get("id") for a in actions
                if a.get("enabled") is not False and a.get("api")]
    assert expect in drivable, (
        f"CONTRACT FAIL: quest {qid} has NO drivable action for its own objective — the rail "
        f"asks for it while the board offers only unrelated fallbacks {drivable}. The guided "
        f"player (and the autoplayer) can never complete it."
    )
    assert _selected(actions).get("id") == expect, (
        f"{qid}: a client following the recommended action would not advance the quest "
        f"(picked {_selected(actions).get('id')!r}, expected {expect!r}). actions={drivable}"
    )


def test_every_live_quest_is_covered_by_flow_or_generic_build_v1() -> None:
    """Nothing new may silently join the chain without a way to drive it."""
    src = (REPO / "game" / "mvp" / "player_flow_v1.py").read_text(encoding="utf-8")
    doc = json.loads((REPO / "game" / "content" / "quests" / "tutorial_questline_vs1.json")
                     .read_text(encoding="utf-8"))
    quests = doc["questlines"]["tutorial_vs1"]["quests"]
    # Objectives the engine drives without a player action, or that a generic
    # branch already covers.
    ENGINE_DRIVEN = {"t2_found_village"}          # created at registration
    GENERIC_BUILD = "t2_build_"                    # startswith branch in the flow
    AUTO_ON_STATE = {"t2_threat_noticed"}          # satisfied by the raid the chain already asks for
    # Documented, deliberate gap — NOT silently tolerated. t2_dd_expedition counts DD
    # expedition sessions (world.stats.dd_expeditions_completed_total / expeditions.json
    # items), driven by EXPEDITION_SEND {hero_id, expedition_key, from_village_id}. The
    # parameterless /api/game/quick/expedition fires the simple pve EXPEDITION and never
    # touches those counters, so wiring it here would promise a quest it cannot complete.
    # Needs a real one-click DD entry point (hero + key selection) first.
    KNOWN_GAPS = {"t2_dd_expedition"}
    uncovered = []
    for q in quests:
        qid = q["id"]
        if qid in ENGINE_DRIVEN or qid in AUTO_ON_STATE or qid.startswith(GENERIC_BUILD):
            continue
        if f'"{qid}"' not in src:
            uncovered.append(qid)
    unexpected = [q for q in uncovered if q not in KNOWN_GAPS]
    assert not unexpected, (
        f"CONTRACT FAIL: these live-chain quests are not referenced by player_flow_v1, so their "
        f"objective has no drivable action: {unexpected}"
    )
    assert set(uncovered) == KNOWN_GAPS, (
        f"the documented flow gap changed: expected {sorted(KNOWN_GAPS)}, found {sorted(uncovered)} — "
        f"if the expedition got wired, delete it from KNOWN_GAPS."
    )
