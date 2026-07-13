"""First-30-min friction fix (owner-approved 2026-07-13): reproduces a real
raid a live playtest lost. Defender {militia:5, archer:1} -> defender
strength = 5 + 2*1 = 7. scout_intel's own formula says "bring 1.5x defender
strength" = 10 militia. The player had exactly 7 (matching what the deck's
OWN recommendation said, at the moment it was shown) and attacked -- lost 4
of 7, zero loot, zero XP.

Root cause: recommended_troops was silently clamped to the player's CURRENT
militia count (`min(rec, pm)`), so the number shown was never allowed to
exceed however many troops the player already had -- it could never honestly
say "you need more than this." The target_deck action gate then used a
separate, looser risk-tier check (not the recommendation itself) to decide
"ready to raid", so the taskmaster's primary CTA said "ready" for a fight
the system's own math already knew was under-strength.

This mirrors the exact bug test_first_conflict_guidance_v1.py fixed for the
EXTREME case (grossly outmatched) -- that fix left this moderate case (attacker
force ~= defender strength, landing in "medium" risk) open, which is exactly
what a scripted first-raid quest target hits.
"""

from __future__ import annotations

from game.mvp.scout_intel_v1 import build_scout_intel
from game.mvp.target_deck_v1 import build_target_deck

_DEFENDER = {"troops": {"militia": 5, "archer": 1}}  # strength = 5 + 2*1 = 7


def _tile():
    return {"x": 5, "y": 0, "terrain_type": "forest", "occupied_by": "npc_village_0",
            "resources": {"wood": 100, "food": 40}}


def test_recommended_troops_not_clamped_to_current_army():
    # Player has exactly the defender's raw strength (7) -- the exact number
    # a naive "match the enemy" reading would suggest, but not the honest
    # 1.5x-margin recommendation the system itself computes.
    intel = build_scout_intel(tile=_tile(), scouted=True, defender=_DEFENDER, player_militia=7)
    rec = intel["recommended_troops"]["militia"]
    assert rec > 7, (
        f"recommended_troops must show the TRUE required force (1.5x defender "
        f"strength=7 -> 10), not clamp down to the player's current army (7); got {rec}"
    )


def test_recommended_action_is_train_more_when_under_the_true_recommendation():
    intel = build_scout_intel(tile=_tile(), scouted=True, defender=_DEFENDER, player_militia=7)
    assert intel["recommended_action"] == "train_more", (
        "with only 7 militia against a target needing ~10, the honest action "
        "is train_more, not raid -- even though risk tier alone reads 'medium'"
    )


def test_target_deck_does_not_offer_ready_raid_below_the_recommendation():
    deck = build_target_deck(
        candidates=[{"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0,
                     "troops": {"militia": 5, "archer": 1}}],
        player_militia=7, scouted_xy={"5,0"}, home_xy=(0, 0),
    )
    t = deck[0]
    assert t["action_kind"] != "raid", (
        f"target_deck must not offer a 'ready' raid CTA when the player is "
        f"below the system's own recommended force; got action_kind={t['action_kind']!r}"
    )
    assert t.get("action_reason") == "outmatched"
    assert int(t.get("militia_needed") or 0) > 7


def test_target_deck_still_offers_raid_once_recommendation_is_met():
    deck = build_target_deck(
        candidates=[{"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0,
                     "troops": {"militia": 5, "archer": 1}}],
        player_militia=10, scouted_xy={"5,0"}, home_xy=(0, 0),
    )
    t = deck[0]
    assert t["action_kind"] == "raid"
    assert t.get("action_reason") == "ready"
