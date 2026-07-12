"""The governor's food-upkeep ratchet must be bounded and player-driven.

Found live twice (owner approved the fix 2026-07-12): the anti-inflation
ratchet in economy_governor.py raised upkeep_rates.food_per_10_troops by
+1 on every "supply spike" with no cap and no decrease path, and counted
NPC villages' resources into total supply. NPC villages hoard at cap by
design, so the "spike" condition was permanently true: the rate ratcheted
forever (observed at 67 on a long-running world, 4 within ~20 ticks on a
fresh one). Net effect: every world food-starves within minutes, new
players' food pins at 0, training rejects with food_deficit, and the
"Road to your first raid" onboarding funnel dies at step 3.

Owner-approved mechanism fix (not a tuning pass): the ratchet considers
PLAYER-owned supply/villages only, is capped, and decays symmetrically
when supply normalizes. The upkeep sink itself stays.
"""

from __future__ import annotations

from game.mvp.economy_governor import UPKEEP_RATE_CAP, govern


def _world():
    return {"params": {"resource_cap": 10}}


def _mk(villages):
    return {"villages": villages}


def _govern(villages, rate):
    ruleset = {"economy_state": {"upkeep_rates": {"food_per_10_troops": int(rate)}}}
    mutations, _ = govern(_world(), _mk(villages), {"offers": {}}, {"heroes": []},
                          tick=5, ruleset=ruleset)
    st = mutations.get("economy_state") or {}
    return (st.get("upkeep_rates") or {}).get("food_per_10_troops")


def test_npc_hoarding_alone_does_not_ratchet_upkeep():
    villages = {
        "npc_village_0": {"owner_id": "npc_0",
                          "resources": {"wood": 5000, "clay": 5000, "iron": 5000, "food": 5000},
                          "buildings": {}},
        "v1": {"owner_id": "p1", "resources": {"wood": 5, "clay": 5, "iron": 5, "food": 5},
               "buildings": {}},
    }
    new_rate = _govern(villages, rate=1)
    assert new_rate is None or int(new_rate) <= 1, (
        f"NPC hoarding alone must not ratchet player upkeep, got rate {new_rate}"
    )


def test_ratchet_is_capped():
    villages = {"v1": {"owner_id": "p1",
                       "resources": {"wood": 100000, "clay": 0, "iron": 0, "food": 0},
                       "buildings": {}}}
    new_rate = _govern(villages, rate=UPKEEP_RATE_CAP)
    assert new_rate is None or int(new_rate) <= UPKEEP_RATE_CAP, (
        f"rate must never exceed the cap {UPKEEP_RATE_CAP}, got {new_rate}"
    )


def test_rate_decays_when_supply_normalizes():
    villages = {"v1": {"owner_id": "p1",
                       "resources": {"wood": 1, "clay": 1, "iron": 1, "food": 1},
                       "buildings": {}}}
    new_rate = _govern(villages, rate=4)
    assert new_rate is not None and int(new_rate) == 3, (
        f"rate must decay by 1 when player supply is back under target, got {new_rate}"
    )


def test_player_spike_still_ratchets_up():
    # the original behavior preserved (mirrors the existing governor test)
    villages = {"v1": {"owner_id": "p1",
                       "resources": {"wood": 1000, "clay": 0, "iron": 0, "food": 0},
                       "buildings": {}}}
    new_rate = _govern(villages, rate=1)
    assert new_rate is not None and int(new_rate) == 2


def test_decay_never_goes_below_one():
    villages = {"v1": {"owner_id": "p1",
                       "resources": {"wood": 1, "clay": 1, "iron": 1, "food": 1},
                       "buildings": {}}}
    new_rate = _govern(villages, rate=1)
    assert new_rate is None or int(new_rate) >= 1, (
        f"decay floor is 1 (the sink stays), got {new_rate}"
    )
