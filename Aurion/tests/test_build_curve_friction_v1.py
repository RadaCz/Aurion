"""Build cost/duration friction rebase (2026-07-13 Round 3, Track A2).

Owner Round 3: "build costy rostou (economy_costs.py: farm lvl1 2/2/1 →
lvl8 35/35/1), ale absolutně triviální — křivka existuje, tření ne."

DECISIONS.md 'Build cost + duration curve rebase' logs the numbers +
reasoning:
  - cost ratio 160/100 → 175/100 (steeper compound at high levels; low
    levels barely change so early game preserved),
  - duration 3 + lvl → 3 + lvl*2 (linear doubling of build time so a
    Lv 8 farm no longer builds in ~10 seconds).

These tests codify the guard so a silent revert to 1.6x or +1/lvl trips
them. Base costs at Lv1 remain unchanged — this rebase touches the
CURVE, not the entry.
"""

from __future__ import annotations

from game.mvp.economy_costs import build_cost, build_duration_ticks


def test_entry_costs_are_a_real_decision_v1() -> None:
    # 2026-07-23 economy-stakes rebase (owner): entry costs were scaled up (x8) so an early
    # building is a real ~30-90s income decision against a lowered starting stock, not a
    # free checkbox. The 1.75x compound curve shape is unchanged (see ratio test below).
    l1 = build_cost("farm", 1)
    assert l1 == {"wood": 16, "clay": 16, "iron": 8, "food": 0}, "farm L1 scaled 8x (2/2/1 -> 16/16/8)"
    # Food producers must NEVER require food to build (P0-3 fresh-guest dead-end guard).
    assert build_cost("crop_field", 1)["food"] == 0
    assert build_cost("farm", 1)["food"] == 0


def test_cost_ratio_steeper_than_prior_curve_v1() -> None:
    """Prior curve 160/100 → farm wood lvl 8 = 2 * 1.6^7 = 53. New curve
    175/100 → 2 * 1.75^7 = ~64. Test asserts the new value is materially
    higher without hard-coding a magic number."""
    farm_l8 = build_cost("farm", 8)["wood"]
    farm_l1 = build_cost("farm", 1)["wood"]
    # Growth from L1 to L8 must exceed the old 26.8x (=1.6^7) factor.
    ratio = farm_l8 / max(1, farm_l1)
    assert ratio >= 30, f"L8/L1 ratio {ratio} must be at least 30 (was ~26.8)"


def test_cost_at_high_levels_meaningful_v1() -> None:
    # Farm Lv 10 must cost enough wood to represent real production time,
    # not a click. At ~5-8 wood/tick baseline production, > 100 wood = ~20 ticks.
    farm_l10 = build_cost("farm", 10)["wood"]
    assert farm_l10 >= 100, (
        f"farm Lv10 wood cost {farm_l10} below 100 — friction still trivial"
    )


def test_duration_low_level_preserved_v1() -> None:
    # A first-tap Lv 1 build must still complete in a handful of ticks so
    # the fresh-guest flow keeps its tempo.
    assert build_duration_ticks(1) <= 6, "Lv1 duration blew up — fresh-guest tempo broken"


def test_duration_high_level_meaningful_v1() -> None:
    # A Lv 10 build must feel like a real wait, not ten seconds real time.
    d10 = build_duration_ticks(10)
    assert d10 >= 20, f"Lv10 build duration {d10} ticks is still trivial"


def test_duration_curve_growth_v1() -> None:
    d1, d5, d10 = build_duration_ticks(1), build_duration_ticks(5), build_duration_ticks(10)
    assert d1 < d5 < d10, f"duration must grow monotonically: {d1} vs {d5} vs {d10}"
    assert (d10 - d5) >= (d5 - d1), (
        f"curve should grow at least linearly across the range: {d1}, {d5}, {d10}"
    )


def test_build_speed_mult_still_scales_v1() -> None:
    d10 = build_duration_ticks(10, build_speed_mult=1.0)
    d10_fast = build_duration_ticks(10, build_speed_mult=2.0)
    assert d10_fast < d10, "build_speed_mult must reduce duration"
    assert d10_fast >= 1, "duration floor at 1 tick"
