"""B8 (playtest 2026-07-26): the guided "Enter dungeon" must send a party that FITS the command cap.

The faithful full-CTA drive threaded to the dungeon, then every guided "Enter dungeon" was rejected
`squad_too_large`: the arm step equips 5x spear_t1, but the guided entry sent the WHOLE home army
(6-8 militia); normalize_stack adds the gear bodies ON TOP → 11-13 vs the tier-1 L1 cap of 8. Owner
decision (party-to-cap): the guided entry sends `militia = squad_cap - gear_bodies` (L1 with 5 gear ->
3 militia + 5 spear = 8, the B3-verified winning party), the rest of the army stays home; computed
dynamically so it scales as the commander levels. A MANUAL over-send still hard-rejects, but with a
persistent, actionable reason (no silent stall — the B1 principle).
"""

from __future__ import annotations

from game.mvp.player_flow_v1 import build_player_flow


def _dungeon_status(*, militia: int, gear: int, hero_level: int, claimable=None, last_rejected=None):
    qr = {"active_id": "t2_spend_dungeon_key", "first_combat_done": True, "label": "Enter a Dungeon"}
    if claimable is not None:
        qr["claimable"] = claimable
    return {
        "village_id": "v1",
        "village": {"id": "v1", "buildings": {"barracks": 1, "workshop": 1},
                    "resources": {"wood": 500, "clay": 500, "iron": 500, "food": 500},
                    "militia_gear": {"unitgear/spear_t1": gear}},
        "troops": {"militia": militia, "scout": 0},
        "hero": {"registered": True, "level": hero_level},
        "quest_rail": qr,
        "items_fungible": {},
        "dungeon_suggestion": {"x": -1, "y": 6},
        "last_rejected": last_rejected,
    }


def _primary(pf):
    return next((a for a in (pf.get("available_actions") or []) if a.get("primary")), None)


def _dungeon_enter(pf):
    return next((a for a in (pf.get("available_actions") or []) if a.get("id") == "dungeon_enter"), None)


def test_guided_dungeon_enter_recommends_within_cap_L1():
    # L1 cap 8, 5 gear -> send 3 militia (3 + 5 = 8, exactly the cap / the B3-verified party).
    pf = build_player_flow(_dungeon_status(militia=6, gear=5, hero_level=1), player_id="p1")
    de = _dungeon_enter(pf)
    assert de, "the dungeon-enter CTA must be offered at the dungeon step"
    assert (de.get("payload") or {}).get("recommended_militia") == 3, (
        f"guided entry must recommend cap(8) - gear(5) = 3 militia; got {de.get('payload')}"
    )


def test_recommended_militia_scales_with_hero_level():
    # L4 cap = 8 + 3 = 11, 5 gear -> could send up to 6, but home militia is only 6 -> min(6, 11-5)=6.
    pf = build_player_flow(_dungeon_status(militia=6, gear=5, hero_level=4), player_id="p1")
    assert (_dungeon_enter(pf).get("payload") or {}).get("recommended_militia") == 6, (
        "recommended militia must scale with the commander's cap (L4 cap 11 - 5 gear = 6, clamped to home)"
    )
    # More gear than the L1 cap allows -> 0 militia (the gear alone fills the cap).
    pf2 = build_player_flow(_dungeon_status(militia=6, gear=8, hero_level=1), player_id="p1")
    assert (_dungeon_enter(pf2).get("payload") or {}).get("recommended_militia") == 0


def test_dungeon_goal_not_hijacked_by_a_stale_claim():
    # A long-done first-quest reward must NOT make current_goal / the primary a "Claim reward" at the
    # dungeon climax (#5) — the card and the button must both be "Enter dungeon".
    claim = [{"id": "t2_build_farm", "label": "Build Crop Field Level 1", "reward": {"wood": 50}}]
    pf = build_player_flow(_dungeon_status(militia=6, gear=5, hero_level=1, claimable=claim), player_id="p1")
    prim = _primary(pf)
    assert prim and prim.get("id") == "dungeon_enter", f"the dungeon step's primary must be Enter dungeon; got {prim}"
    goal = pf.get("current_goal") or {}
    assert goal.get("id") != "claim_reward", f"current_goal must not be a stale claim at the dungeon step; got {goal}"
    # claim stays reachable as a SECONDARY action (present, not primary).
    claim_act = next((a for a in pf.get("available_actions") or [] if a.get("id") == "claim_reward"), None)
    assert claim_act and not claim_act.get("primary"), "claim must remain a reachable secondary, just not the goal"


def test_squad_too_large_reject_is_persistent_and_actionable():
    # A manual over-send hard-rejects — the flow must surface a persistent, actionable reason (cap +
    # "smaller strike force"), not a vanishing toast.
    lr = {"command_type": "DUNGEON_RAID", "reason": "squad_too_large"}
    pf = build_player_flow(_dungeon_status(militia=8, gear=5, hero_level=1, last_rejected=lr), player_id="p1")
    w = next((x for x in pf.get("warnings") or [] if x.get("kind") == "squad_too_large"), None)
    assert w, "a squad_too_large rejection must surface a dedicated warning"
    s = str(w.get("summary") or "").lower()
    assert "smaller" in s and ("commander" in s or "cap" in s or "leads at most" in s), (
        f"the warning must be actionable (send a smaller strike force / the cap); got {w.get('summary')!r}"
    )
