"""The warehouse cap is ONE number everywhere — no +250/+200 lie.

The upgrade preview (production_engine._resource_cap = 1200 + 250/warehouse) advertised +250,
while the HUD cap (status_cli building_effects.resource_cap) and the per-tick storage clamp
(tick_runner._village_resource_cap) used 1500 + 200/warehouse. So a warehouse was sold as +250
capacity but delivered +200, and the displayed cap never matched what a village could hold. All
three now use the production snapshot's 1200 + 250/warehouse.
"""

from __future__ import annotations

from game.mvp.production_engine import _resource_cap
from game.mvp.tick_runner import _village_resource_cap


def test_storage_clamp_matches_the_production_snapshot_cap():
    # The per-tick storage clamp must equal the cap the UI computes from the production
    # snapshot — one formula, for every warehouse level.
    for wh in (0, 1, 2, 3, 5, 10):
        clamp = _village_resource_cap({"resource_cap": 1500}, {"warehouse": wh})
        snapshot = _resource_cap(1200, wh, 250, 0.0)
        assert clamp == snapshot, f"warehouse {wh}: clamp {clamp} != snapshot {snapshot}"


def test_warehouse_step_is_the_advertised_250():
    c0 = _village_resource_cap({}, {"warehouse": 0})
    c1 = _village_resource_cap({}, {"warehouse": 1})
    assert c0 == 1200, f"base cap must match the snapshot SSOT (1200), got {c0}"
    assert c1 - c0 == 250, f"a warehouse level must deliver the advertised +250, got {c1 - c0}"
