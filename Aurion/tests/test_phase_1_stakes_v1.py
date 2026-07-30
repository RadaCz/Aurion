"""LOCK (Phase 1 STAKES, 2026-07-30 v2 — escalating tension) — the
"flat as a plank" combat fix pinned as an invariant, plus the owner's
strengthen-2026-07-30 call: ignored stakes must ESCALATE, not sit as
a constant delta.

Owner brief 2026-07-30 (root-first combat rebuild):
    Stakes = ignoring a threat MEASURABLY hurts and ESCALATES. First
    tutorial strike stays survivable; 2nd/3rd strikes really return
    the player back — víc levelů / klíčová budova + reálné suroviny +
    vojska, škálováno s threat levelem.

Bands pin patterns, not magic numbers. See
tools.phase1_stakes_certification_v1 for the numeric report.

Invariants:
  Single-strike cohort (baseline mechanic — Phase 1 v1 contract):
    1. Every IGNORED scenario is HEAVY_COST.
    2. Every IGNORED scenario loses ≥1 building level.
    3. Every PREPARED scenario is LIGHT_COST.
    4. Every PREPARED scenario loses 0 buildings.
    5. PREPARED cost < IGNORED cost per cohort.

  Escalation series (Phase 1 v2 — owner strengthen):
    6. First strike stays a tutorial-mercy tap (≤1 building down,
       no resource siphon — the newbie learns).
    7. Second strike hurts MORE than the first (more buildings OR
       more resources).
    8. Third strike hurts MORE than the second — measurable curve.
    9. Cumulative cost across 3 strikes is at least 4× the first-
       strike cost (owner: "delta → hurts + escalates").

  Report:
    10. Report shape stable.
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


# ── single-strike mechanic (v1 baseline) ───────────────────────────────

def test_ignored_scenarios_are_heavy_cost_v1(report) -> None:
    for label in IGNORED_LABELS:
        r = _row(report, label)
        assert r["verdict"] == "HEAVY_COST", (
            f"PHASE 1 STAKES FAIL: {label} verdict={r['verdict']} not HEAVY_COST. "
            f"troops_lost={r['troops_lost']}, res_lost={r['resources_lost']}, "
            f"bldg_dmg={r['buildings_damaged']}"
        )


def test_ignored_scenarios_lose_a_building_v1(report) -> None:
    for label in IGNORED_LABELS:
        r = _row(report, label)
        assert r["buildings_damaged"] >= 1, (
            f"PHASE 1 FAT-TAIL FAIL: {label} lost {r['buildings_damaged']} building levels."
        )


def test_prepared_scenarios_are_light_cost_v1(report) -> None:
    for label in PREPARED_LABELS:
        r = _row(report, label)
        assert r["verdict"] == "LIGHT_COST", (
            f"PHASE 1 PREP FAIL: {label} verdict={r['verdict']} not LIGHT_COST."
        )


def test_prepared_scenarios_never_lose_a_building_v1(report) -> None:
    for label in PREPARED_LABELS:
        r = _row(report, label)
        assert r["buildings_damaged"] == 0, (
            f"PHASE 1 PREP FAIL: {label} lost {r['buildings_damaged']} building levels."
        )


def test_prep_cost_is_below_ignore_cost_v1(report) -> None:
    cohorts = [
        ("tut_ignored", "tut_prepared"),
        ("mid_ignored", "mid_prepared"),
        ("late_ignored", "late_prepared"),
    ]
    for ig_lbl, pr_lbl in cohorts:
        ig = _row(report, ig_lbl)
        pr = _row(report, pr_lbl)
        ig_cost = ig["buildings_damaged"] * 1000 + ig["troops_lost"] * 10 + ig["resources_lost"]
        pr_cost = pr["buildings_damaged"] * 1000 + pr["troops_lost"] * 10 + pr["resources_lost"]
        assert pr_cost < ig_cost, (
            f"PHASE 1 EDGE FAIL: {pr_lbl} cost_index={pr_cost} not < {ig_lbl} cost_index={ig_cost}."
        )


# ── escalation series (v2 owner strengthen) ────────────────────────────

def _series(report: dict) -> list:
    return report["ignored_series_3_strikes"]


def test_first_strike_is_survivable_v1(report) -> None:
    """Owner: tutoriálovou první hrozbu nech přežitelnou."""
    s1 = _series(report)[0]
    assert int(s1["buildings_damaged"]) <= 1, (
        f"PHASE 1 TUTORIAL FAIL: first strike damaged {s1['buildings_damaged']} "
        f"buildings > 1 cap. Newbie mercy invariant violated."
    )
    assert (s1["band_siphon_bp"] or 0) == 0, (
        f"PHASE 1 TUTORIAL FAIL: first strike has siphon_bp={s1['band_siphon_bp']} "
        f"> 0 — should be a mercy tap without resource siphon."
    )


def test_second_strike_hurts_more_than_first_v1(report) -> None:
    """Owner: od 2.-3. hrozby ignorování reálně vrátí hráče zpět."""
    s = _series(report)
    s1, s2 = s[0], s[1]
    cost1 = int(s1["buildings_damaged"]) * 1000 + int(s1["resources_lost"])
    cost2 = int(s2["buildings_damaged"]) * 1000 + int(s2["resources_lost"])
    assert cost2 > cost1, (
        f"PHASE 1 ESCALATION FAIL: strike 2 cost {cost2} <= strike 1 cost {cost1}. "
        f"Owner: strikes must escalate, not repeat as constant delta."
    )


def test_third_strike_hurts_more_than_second_v1(report) -> None:
    s = _series(report)
    s2, s3 = s[1], s[2]
    cost2 = int(s2["buildings_damaged"]) * 1000 + int(s2["resources_lost"])
    cost3 = int(s3["buildings_damaged"]) * 1000 + int(s3["resources_lost"])
    assert cost3 > cost2, (
        f"PHASE 1 ESCALATION FAIL: strike 3 cost {cost3} <= strike 2 cost {cost2}. "
        f"Escalation must continue past strike 2."
    )


def test_cumulative_cost_is_4x_first_strike_v1(report) -> None:
    """Owner target: 'hurts + escalates', not 'delta'. Total across
    3 ignored strikes must be at least 4× the first-strike cost."""
    s = _series(report)
    cost1 = int(s[0]["buildings_damaged"]) * 1000 + int(s[0]["resources_lost"])
    total = sum(int(x["buildings_damaged"]) * 1000 + int(x["resources_lost"]) for x in s)
    assert total >= 4 * cost1, (
        f"PHASE 1 ESCALATION FAIL: 3-strike cumulative cost {total} < 4× first-"
        f"strike cost ({4 * cost1}). Escalation curve too shallow — feels like a "
        f"constant delta rather than mounting tension."
    )


def test_report_shape_stable_v1(report) -> None:
    assert report.get("schema") == "phase1_stakes_certification_v1"
    assert isinstance(report.get("rows"), list) and len(report["rows"]) >= 7
    assert isinstance(report.get("ignored_series_3_strikes"), list) and \
        len(report["ignored_series_3_strikes"]) == 3
    required_fields = {
        "label", "atk_militia", "def_wall_lv", "battle_winner",
        "troops_lost", "resources_lost", "buildings_damaged",
        "verdict",
    }
    for r in report["rows"]:
        missing = required_fields - set(r.keys())
        assert not missing, f"row {r.get('label')} missing fields: {missing}"
    for s in report["ignored_series_3_strikes"]:
        for k in ("strike_id", "atk_militia", "battle_winner",
                  "troops_lost", "resources_lost", "buildings_damaged",
                  "band_strike_n", "band_downgrades", "band_siphon_bp"):
            assert k in s, f"escalation row {s.get('strike_id')} missing {k!r}"
