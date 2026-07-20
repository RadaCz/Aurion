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

2026-07-20: the equip action first shipped as EQUIP_GEAR on the hero stash.
Wrong system — GEAR_EQUIPPED counts village.militia_gear (quests_v1.py:340-347),
which EQUIP_VILLAGERS fills from unitgear/* fungibles. Repointed.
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
        {"items_fungible": {"unitgear/spear_t1": 5, "bp/unit_spear_t1": 1}},
        "equip_villagers",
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
    KNOWN_GAPS: set = set()   # every live quest objective is now drivable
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
        f"the documented flow gap changed: expected {sorted(KNOWN_GAPS)}, found {sorted(uncovered)}"
    )


@pytest.mark.slow_io
def test_flow_actually_receives_the_surfaces_its_actions_read_v1(tmp_path) -> None:
    """The flow's guided actions must not read keys the real caller never passes.

    2026-07-20: equip_gear/research_start/the expedition chain were verified only
    against a synthesised status dict, so they passed while being dead in
    production — status_cli built player_flow from a dict with no `hero`,
    `inventory` or `active_expeditions`, and the expedition rail sat on
    "Wake your commander" forever with the commander already awake
    (autoplayer: 173 steps on t2_dd_expedition, hero registered=True).

    Capture the dict the REAL status path hands to build_player_flow.
    """
    import game.mvp.player_flow_v1 as flow_mod
    from game.client_writer import write_command
    from game.mvp.status_cli import read_status_summary
    from game.mvp.tick_runner import init_workdir, run_tick

    wd = str(tmp_path)
    init_workdir(wd, seed=1, season_length_ticks=1000)
    write_command(wd, "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    run_tick(wd, contract_path=str(REPO / "game" / "contracts" / "game_contract_v0.json"))

    seen: dict = {}
    original = flow_mod.build_player_flow

    def _capture(status, *, player_id):
        seen["keys"] = set((status or {}).keys())
        return original(status, player_id=player_id)

    flow_mod.build_player_flow = _capture
    try:
        read_status_summary(wd, "p1")
    finally:
        flow_mod.build_player_flow = original

    assert seen.get("keys"), "build_player_flow was never called by the real status path"
    required = {"hero", "inventory", "active_expeditions", "items_fungible"}
    missing = sorted(required - seen["keys"])
    assert not missing, (
        f"CONTRACT FAIL: player_flow actions read {missing}, but the real status path "
        f"does not pass those keys — every action depending on them is dead in "
        f"production while unit tests on a synthesised status stay green."
    )
    # Documented, measured gap. research_start reads `research_surface`, which
    # status_cli computes ~500 lines BELOW this call and which depends on
    # keys_owned/unitgear_owned (themselves derived from `fungible`, also below).
    # Hoisting it is a chain of moves inside a 2000-line function, so it gets its
    # own slice. Until then the corridor stops at t2_research: measured, the rail
    # offers ['guide_village', 'build_farm'] with no drivable research action.
    assert "research_surface" not in seen["keys"], (
        "research_surface is now passed — delete this assertion and the KNOWN_GAPS "
        "entry for t2_research; the corridor should reach the market steps."
    )
