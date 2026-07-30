"""LOCK (Phase 1 STAKES, 2026-07-30) — the "flat as a plank" combat
fix pinned as an invariant.

Owner brief 2026-07-30 (root-first combat rebuild): an IGNORED
retaliation must measurably HURT (troops / resources / building
level), and a PREPARED defense must reduce that cost to a bleed.
This lock pins the observed bands from
`tools.phase1_stakes_certification_v1.certify()` so any future edit
that softens ignored-cost OR trivializes prepared-cost fires here.

Bands pin patterns, not magic numbers:
    HEAVY_COST = building damage OR ≥6 troops lost OR ≥300 res lost.
    LIGHT_COST = ≤5 troops OR ≤299 res lost, no building damage.
    ZERO_COST  = ~zero troops AND ≤10 res AND no building damage.

Invariants:
  1. Every IGNORED scenario is HEAVY_COST — the fat-tail cost fires.
  2. Every PREPARED scenario is LIGHT_COST — prep meaningfully
     reduces cost but is NOT free.
  3. IGNORED loses at least one building level (that's the whole
     point — troops+loot alone left ignoring free).
  4. PREPARED never loses a building level (rebuild lag is the
     penalty for ignoring, not for preparing).
  5. Report shape stable (schema + row fields present).
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase1_stakes_certification_v1 import certify
    return certify()


def _row(report: dict, label: str) -> dict:
    for r in report["rows"]:
        if r["label"] == label:
            return r
    raise AssertionError(f"phase 1 report missing row label={label}")


IGNORED_LABELS = ("tut_ignored", "mid_ignored", "late_ignored")
PREPARED_LABELS = ("tut_prepared", "tut_walled", "mid_prepared", "late_prepared")


def test_ignored_scenarios_are_heavy_cost_v1(report) -> None:
    """Root fix invariant: ignoring an incoming attack MUST hurt.

    Before Phase 1 building damage was authored, an ignored retaliation
    cost 0 troops (none home) + 36 resources (0.75% of storage) + 0
    buildings = literal zero stakes. This locks that IGNORED now hits
    the HEAVY_COST band across all three cohorts.
    """
    for label in IGNORED_LABELS:
        r = _row(report, label)
        assert r["verdict"] == "HEAVY_COST", (
            f"PHASE 1 STAKES FAIL: {label} verdict={r['verdict']} not HEAVY_COST. "
            f"An ignored retaliation must measurably hurt — otherwise the whole "
            f"threat mechanic is a decoration. troops_lost={r['troops_lost']}, "
            f"res_lost={r['resources_lost']}, bldg_dmg={r['buildings_damaged']}"
        )


def test_ignored_scenarios_lose_a_building_v1(report) -> None:
    """The fat-tail cost that makes ignore-cost non-trivial: at least
    one building level down. Without this, an ignored retaliation
    costs only what the attacker can loot at a wide-open village —
    which is bounded and easily recovered."""
    for label in IGNORED_LABELS:
        r = _row(report, label)
        assert r["buildings_damaged"] >= 1, (
            f"PHASE 1 FAT-TAIL FAIL: {label} lost {r['buildings_damaged']} "
            f"building levels. The Phase 1 root fix is building damage on lost "
            f"retaliations — if this drops to 0, retaliation is back to being "
            f"a decoration (troops+loot alone are trivial to rebuild)."
        )


def test_prepared_scenarios_are_light_cost_v1(report) -> None:
    """Prep must MATTER: a prepared defense reduces IGNORED's heavy
    cost to a bleed (LIGHT_COST), not zero. Zero would mean prep is
    a free auto-win — that flattens the decision the other way."""
    for label in PREPARED_LABELS:
        r = _row(report, label)
        assert r["verdict"] == "LIGHT_COST", (
            f"PHASE 1 PREP FAIL: {label} verdict={r['verdict']} not LIGHT_COST. "
            f"A prepared defense should cost something (a bleed) but never as "
            f"much as ignoring. If ZERO_COST, prep is a free auto-win → "
            f"decision loses its edge. If HEAVY_COST, prep didn't do its job."
        )


def test_prepared_scenarios_never_lose_a_building_v1(report) -> None:
    """The rebuild-lag penalty is ignore's exclusive cost — a prepared
    defense must not lose a building level. Losing one would say
    'prepare or don't, either way the wall drops' → why prepare?"""
    for label in PREPARED_LABELS:
        r = _row(report, label)
        assert r["buildings_damaged"] == 0, (
            f"PHASE 1 PREP FAIL: {label} lost {r['buildings_damaged']} "
            f"building levels ({r['buildings_damaged_ids']}). Prepared defenses "
            f"WIN the battle; the building-damage module only fires on defender "
            f"loss. If this trips, the trigger criteria drifted."
        )


def test_report_shape_stable_v1(report) -> None:
    """Guard against silent format drift — every downstream reads
    these fields."""
    assert report.get("schema") == "phase1_stakes_certification_v1"
    assert isinstance(report.get("rows"), list) and len(report["rows"]) >= 7
    required_fields = {
        "label", "atk_militia", "def_wall_lv", "battle_winner",
        "troops_lost", "resources_lost", "buildings_damaged",
        "buildings_damaged_ids", "verdict",
    }
    for r in report["rows"]:
        missing = required_fields - set(r.keys())
        assert not missing, f"Phase 1 report row {r.get('label')} missing fields: {missing}"


def test_prep_cost_is_below_ignore_cost_v1(report) -> None:
    """Meta-invariant: for every cohort, PREPARED's cost is strictly
    LOWER than IGNORED's cost. Otherwise the decision has no edge."""
    cohorts = [
        ("tut_ignored", "tut_prepared"),
        ("mid_ignored", "mid_prepared"),
        ("late_ignored", "late_prepared"),
    ]
    for ig_lbl, pr_lbl in cohorts:
        ig = _row(report, ig_lbl)
        pr = _row(report, pr_lbl)
        # Building damage weighted heavier than troops or resources.
        ig_cost = ig["buildings_damaged"] * 1000 + ig["troops_lost"] * 10 + ig["resources_lost"]
        pr_cost = pr["buildings_damaged"] * 1000 + pr["troops_lost"] * 10 + pr["resources_lost"]
        assert pr_cost < ig_cost, (
            f"PHASE 1 EDGE FAIL: {pr_lbl} cost_index={pr_cost} not < {ig_lbl} "
            f"cost_index={ig_cost}. If prep costs the same or more than ignore, "
            f"the whole stakes decision is a wash."
        )
