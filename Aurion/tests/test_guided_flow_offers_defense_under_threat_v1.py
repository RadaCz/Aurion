"""#4b: the guided flow must let the player ACTUALLY react to an inbound raid, not just watch it.

Radek's call: the retaliation keeps its bite (the tension is fair once it is visible + cancellable),
but — like #3 surfaces the first raid — the guided rail must, while a strike is inbound AND still
cancellable, offer a drivable PATROL as the primary CTA so the player can turn it back and keep their
loot. It must NOT offer PATROL once the raiders leave the warning window (can_cancel False): PATROL is
a no-op then, so a "turn back the strike" CTA would be a dead click that silently spends food.

Guards: with status.threat.incoming + can_cancel, available_actions[0] is a drivable defend_patrol
(POSTs the real PATROL command), phase=="defending", current_goal matches (no split-brain). With
incoming but can_cancel False, no defend_patrol is offered. With no threat, the flow is unchanged.
"""

from __future__ import annotations

import copy

from game.mvp.player_flow_v1 import build_player_flow


def _status(*, threat=None, militia=2, buildings=None):
    blds = buildings if buildings is not None else {"farm": 1, "lumberyard": 1}
    s = {
        "tick": 20, "village_id": "v_001",
        "village": {"id": "v_001", "resources": {"wood": 200, "clay": 200, "iron": 200, "food": 200},
                    "buildings": blds},
        "troops": {"militia": militia, "archer": 0, "scout": 0},
        "queues": {"build": [], "train": []},
        "economy_pressure": [],
        "player_feed": [],
        "last_rejected": None,
        "map_guidance": {},
        "target_deck": [],
    }
    if threat is not None:
        s["threat"] = threat
    return s


def _threat(*, incoming, can_cancel, can_patrol=None, eta=10, level="DANGER"):
    # can_patrol defaults to can_cancel (the common case: cancellable AND affordable); pass it
    # explicitly to model a cancellable-but-food-poor strike (can_cancel True, can_patrol False).
    if can_patrol is None:
        can_patrol = can_cancel
    return {"value": 120, "value_100": 100, "level": level,
            "thresholds": {"wary": 60, "danger": 120},
            "incoming": incoming, "eta_ticks": eta,
            "can_cancel": can_cancel, "can_patrol": can_patrol, "cancel_deadline_tick": 999}


def _primary(pf):
    return next((a for a in (pf.get("available_actions") or []) if a.get("primary")), None)


def _by_id(pf, aid):
    return next((a for a in (pf.get("available_actions") or []) if a.get("id") == aid), None)


def test_inbound_cancellable_strike_offers_patrol_as_primary():
    pf = build_player_flow(_status(threat=_threat(incoming=True, can_cancel=True, eta=9)), player_id="p1")
    acts = pf.get("available_actions") or []
    assert acts and acts[0].get("id") == "defend_patrol", (
        f"a cancellable inbound strike must front a defend_patrol CTA; got {[a.get('id') for a in acts]}"
    )
    prim = _primary(pf)
    assert prim and prim.get("id") == "defend_patrol", f"primary must be the defense CTA; got {prim}"
    # Drivable: real command endpoint + the exact PATROL body defense_decision.js sends.
    assert prim.get("api") == "/api/game/command"
    assert prim.get("payload") == {"type": "PATROL", "payload": {"village_id": "v_001"}}
    assert prim.get("enabled") is True
    assert pf.get("phase") == "defending"
    # goal == primary (no split-brain — the flow-contract fixtures encode this invariant).
    assert (pf.get("current_goal") or {}).get("id") == "defend_patrol"


def test_defense_cta_meets_the_every_action_contract():
    pf = build_player_flow(_status(threat=_threat(incoming=True, can_cancel=True)), player_id="p1")
    for a in pf.get("available_actions") or []:
        assert a.get("api"), a
        assert ("query" in a) or ("payload" in a), a
        assert "enabled" in a, a


def test_uncancellable_strike_does_not_offer_patrol():
    # Raiders already left the warning window (travel phase): PATROL is a no-op, so it must NOT be a CTA.
    pf = build_player_flow(_status(threat=_threat(incoming=True, can_cancel=False, eta=4)), player_id="p1")
    assert _by_id(pf, "defend_patrol") is None, "PATROL must not be offered once the strike is uncancellable (dead CTA)"
    assert pf.get("phase") != "defending"


def test_unaffordable_patrol_does_not_offer_cta():
    # Cancellable in TIME but food < PATROL_FOOD_COST: the PATROL command hard-rejects
    # (patrol_not_enough_food) and the strike still lands, so a "turn back the strike" CTA here is a
    # dead click. The guided flow gates on can_patrol (cancellable AND affordable), not just timing.
    pf = build_player_flow(
        _status(threat=_threat(incoming=True, can_cancel=True, can_patrol=False)), player_id="p1")
    assert _by_id(pf, "defend_patrol") is None, "PATROL must not be offered when the player can't afford it (dead CTA)"
    assert pf.get("phase") != "defending"


def test_no_threat_leaves_the_flow_unchanged():
    base = build_player_flow(_status(threat=None), player_id="p1")
    calm = build_player_flow(_status(threat=_threat(incoming=False, can_cancel=False, level="CALM")), player_id="p1")
    assert _by_id(base, "defend_patrol") is None and _by_id(calm, "defend_patrol") is None
    assert base.get("phase") != "defending" and calm.get("phase") != "defending"


def test_pure_does_not_mutate_status():
    st = _status(threat=_threat(incoming=True, can_cancel=True))
    snapshot = copy.deepcopy(st)
    build_player_flow(st, player_id="p1")
    assert st == snapshot, "build_player_flow must not mutate its input status"
