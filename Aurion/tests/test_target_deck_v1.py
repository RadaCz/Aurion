"""Target deck (v648): ranked server targets with risk/reward/action."""

from game.mvp.target_deck_v1 import build_target_deck


def _deck(cands, militia=6, scouted=None, home=(0, 0)):
    return build_target_deck(candidates=cands, player_militia=militia,
                             scouted_xy=set(scouted or []), home_xy=home)


def test_scouted_weak_camp_offers_raid_payload():
    deck = _deck([{"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0, "troops": {"militia": 2}}],
                 scouted=["5,0"])
    t = deck[0]
    assert t["kind"] == "npc_camp"
    assert t["action_kind"] == "raid"
    assert t["action"]["api"] == "/api/game/quick/raid"
    assert t["action"]["payload"]["militia"] >= 1 and t["action"]["payload"]["x"] == 5


def test_unscouted_target_offers_scout_not_raid():
    deck = _deck([{"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0, "troops": {"militia": 2}}],
                 scouted=[])  # not scouted
    t = deck[0]
    assert t["known"] is False
    assert t["action_kind"] == "scout"
    assert "militia" not in t["action"]["payload"]


def test_stable_ordering_low_risk_first():
    cands = [
        {"id": "a", "owner_id": "npc_0", "x": 9, "y": 0, "troops": {"militia": 40}},  # strong/high risk
        {"id": "b", "owner_id": "npc_1", "x": 2, "y": 0, "troops": {"militia": 1}},   # weak/low risk
    ]
    deck = _deck(cands, scouted=["9,0", "2,0"])
    assert deck[0]["tile"]["x"] == 2  # low-risk weak camp ranks first


def test_no_units_never_recommends_raid():
    deck = _deck([{"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0, "troops": {"militia": 2}}],
                 militia=0, scouted=["5,0"])
    assert all(t["action_kind"] != "raid" for t in deck)
