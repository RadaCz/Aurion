"""The guided flow must let the player ACTUALLY raid once they have the recommended army.

Live E2E (2026-07-24): quest t2_npc_win ("Win Your First Battle") active, 15 militia, the NPC camp
scouted — but player_flow only offered [claim_reward, train_militia], hasAttackAction=false, because
the target deck stamps action_kind="scout" whenever the camp is "outmatched" (army_mission_v1:65) and
player_flow (435-447) trains forever while it stays "scout". The map-tile modal DOES offer the raid at
the recommended force (player-decides, art.5); the guided taskmaster never does — so the player is stuck
before the first battle and everything past it (expedition/dungeon/gear) is unreachable via the rail.

This guards: with a scouted target and militia >= the camp's recommended, the guided flow surfaces a
drivable RAID action (not another train click).
"""

from __future__ import annotations

from game.mvp.player_flow_v1 import build_player_flow


def _status(militia: int, recommended: int):
    return {
        "village_id": "v1",
        "village": {
            "id": "v1",
            "buildings": {"farm": 3, "lumberyard": 2, "clay_pit": 1, "iron_mine": 1, "barracks": 1},
            "resources": {"wood": 600, "clay": 400, "iron": 400, "crop": 500},
        },
        "troops": {"militia": militia, "scout": 1},
        "quest_rail": {"active_id": "t2_npc_win", "first_combat_done": False,
                       "label": "Win Your First Battle"},
        "target_deck": [{
            "action_kind": "scout",          # deck deems us outmatched -> stays "scout"
            "action_reason": "outmatched",
            "known": True,                    # the camp IS scouted
            "recommended_troops": {"militia": recommended},
            "tile": {"x": 5, "y": 0},
            "headline": "NPC camp (5,0)",
            "action": {"api": "/api/game/quick/scout", "payload": {"x": 5, "y": 0}},
        }],
    }


def _primary(pf):
    return next((a for a in (pf.get("available_actions") or []) if a.get("primary")), None)


def _is_attack(a):
    if not a:
        return False
    s = (str(a.get("id", "")) + " " + str(a.get("api", ""))).lower()
    return "raid" in s or "attack" in s


def test_guided_npc_win_offers_a_raid_when_army_meets_recommended():
    # 15 militia vs a camp recommending 10 — the player is ready enough to attempt the raid.
    pf = build_player_flow(_status(militia=15, recommended=10), player_id="p1")
    acts = pf.get("available_actions") or []
    assert any(_is_attack(a) and a.get("enabled") is not False and a.get("api") for a in acts), (
        "guided t2_npc_win with militia >= recommended must offer a drivable raid action; "
        f"got actions {[a.get('id') for a in acts]}"
    )
    assert _is_attack(_primary(pf)), (
        f"the primary CTA must be the raid, not another train/scout; got {_primary(pf)}"
    )


def test_guided_npc_win_still_trains_when_under_recommended():
    # B2: the guided first-raid recommendation is CAPPED (min(recommended, 6)) so a drip-reinforced camp
    # can't make it an endless wall. 5 militia is still under the capped force -> honestly train first.
    # (8 militia would now raid: past the cap, the reinforced camp is beatable — see the winnable test.)
    pf = build_player_flow(_status(militia=5, recommended=15), player_id="p1")
    prim = _primary(pf)
    assert prim is not None and "train" in str(prim.get("id", "")).lower(), (
        f"under the capped recommended force the primary should still be train; got {prim}"
    )
