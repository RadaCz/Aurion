"""Scout ops — deterministic risk math (slice 2, pure module).

Locks scout_ops_v1: defense bands (0/10/25/40%), deterministic per-scout loss
from hash(seed+event_id+idx), the "Scouts I" halving, and consume/return.
No RNG, no wall-clock — same inputs must give byte-identical outcomes.
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp import scout_ops_v1 as ops


def test_defense_band_mapping():
    assert ops.defense_band(occupied=False, strength=None) == "none"
    assert ops.defense_band(occupied=False, strength=99) == "none"
    assert ops.defense_band(occupied=True, strength=None) == "weak"   # occupied, no estimate
    assert ops.defense_band(occupied=True, strength=0) == "none"
    assert ops.defense_band(occupied=True, strength=3) == "weak"
    assert ops.defense_band(occupied=True, strength=10) == "medium"
    assert ops.defense_band(occupied=True, strength=40) == "strong"


def test_target_strength_mapping():
    assert ops.target_strength(occupied_by=None) is None
    assert ops.target_strength(occupied_by="npc_0", npc_tier=1) == 5       # weak
    assert ops.target_strength(occupied_by="npc_0", npc_tier=2) == 12      # medium
    assert ops.target_strength(occupied_by="npc_0", npc_tier=3) == 20      # strong
    assert ops.target_strength(occupied_by="rival_1", rival_troops={"militia": 50}) == 50
    assert ops.target_strength(occupied_by="rival_1", rival_troops={"militia": 3, "archer": 2}) == 7


def test_band_loss_pct_curve():
    assert ops.band_loss_pct("none") == 0
    assert ops.band_loss_pct("weak") == 10
    assert ops.band_loss_pct("medium") == 25
    assert ops.band_loss_pct("strong") == 40
    assert ops.band_loss_pct("garbage") == 10  # occupied default


def test_no_defenders_never_lose():
    survivors, lost = ops.scout_loss_roll(seed=7, event_id="e1", count=5, band="none")
    assert (survivors, lost) == (5, 0)


def test_roll_is_deterministic():
    a = ops.scout_loss_roll(seed=42, event_id="evt_abc", count=5, band="strong")
    b = ops.scout_loss_roll(seed=42, event_id="evt_abc", count=5, band="strong")
    assert a == b
    # survivors + lost always conserve the sent count
    assert a[0] + a[1] == 5


def test_all_dead_is_reachable_and_conserves():
    # Search deterministically for an event_id where a strong-band single scout dies.
    found = None
    for i in range(200):
        s, l = ops.scout_loss_roll(seed=1, event_id=f"e{i}", count=1, band="strong")
        if s == 0 and l == 1:
            found = f"e{i}"
            break
    assert found is not None, "a strong-band scout must be able to die (all-dead reachable)"


def test_scouts_i_research_halves_losses():
    # Over a fixed cohort, halving the threshold cannot increase losses and does
    # reduce them for the strong band.
    base = sum(ops.scout_loss_roll(seed=s, event_id="e", count=8, band="strong")[1] for s in range(40))
    halved = sum(
        ops.scout_loss_roll(seed=s, event_id="e", count=8, band="strong", loss_reduction_milli=500)[1]
        for s in range(40)
    )
    assert halved <= base
    assert halved < base, "Scouts I must actually reduce total losses"


def test_consume_and_credit_roundtrip():
    v = {"troops": {"scout": 4, "militia": 2}}
    assert ops.consume_scouts(v, 3) == 3
    assert v["troops"]["scout"] == 1
    # cannot consume more than available
    assert ops.consume_scouts(v, 5) == 1
    assert v["troops"]["scout"] == 0
    ops.credit_survivors(v, 2)
    assert v["troops"]["scout"] == 2
    # militia untouched throughout
    assert v["troops"]["militia"] == 2
