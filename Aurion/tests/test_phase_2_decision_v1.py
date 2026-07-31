"""LOCK (Phase 2 COMBAT = DECISION v3, 2026-07-30) — counter-toggle
disconfirming test is the PRIMARY invariant. Every RPS matchup must
prove COUNTERS drive the outcome, not raw stats.

Owner strengthen 2026-07-30 (Phase 2 v2 false-pass verdict):
    "Neměř swing (může být z čehokoli), měř, že countery jsou
    PŘÍČINOU. Vypni counter matici (vynuluj bonusy) a dokaž, že se
    výsledek ZMĚNÍ. Když counter-on == counter-off, rozhoduje hrubá
    síla, ne RPS = fail."

v1 (4968b0e) checked (comp, tactic) variance — missed dominant
archer_heavy comp.
v2 (01b0f3b) added felt-band swing — FALSE PASS, swing was raw stats
per counter-toggle probe (11/12 cells identical ON vs OFF).
v3 (this) uses counter-toggle as PRIMARY certification. Each RPS
matchup runs twice, with and without counter bonuses, and must show
a winner flip OR >= 15pp loss delta. If not, that tag is decorative
and the RPS invariant fails.

Retune shipped with this slice (units_v1.json spear_t1 / skirmisher_t1
/ heavy_cav_t1 / light_cav_t1, counters_v1.json bonus_bp 1500 -> 4000
for the core RPS trio, max_total_bonus_bp 4000 -> 6000).

Invariants:
  1. All RPS matchups are counter-driven (flip OR >=15pp delta).
  2. >= 1 matchup shows a WINNER FLIP (strongest signal — counter
     literally decides who wins).
  3. Report shape stable.

The RPS trio probed:
  - spear (anti_cav) vs cavalry
  - skirmisher (anti_ranged) vs archer
  - archer (anti_infantry) vs militia
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase2_decision_certification_v1 import certify
    return certify()


def test_every_rps_matchup_is_counter_driven_v1(report) -> None:
    """The core invariant: for EVERY RPS pair, toggling counters off
    must change the outcome (winner flip OR >=15pp loss delta).
    Otherwise the tag is decoration and Phase 2 is a false pass —
    exactly the failure mode of v2."""
    not_driven = [r for r in report["rows"] if not r["counter_driven"]]
    assert not not_driven, (
        f"PHASE 2 COUNTER-TOGGLE FAIL: {len(not_driven)} RPS matchup(s) "
        f"identical ON vs OFF — raw stats decided, not tags:\n  " +
        "\n  ".join(
            f"{r['label']} tag={r['counter_tag']}: on={r['on']} off={r['off']} "
            f"delta={r['loss_delta_pct']}pp"
            for r in not_driven
        )
    )


def test_at_least_one_winner_flip_v1(report) -> None:
    """Winner flip is the strongest counter signal — the tag literally
    decides who wins. At least one matchup must flip."""
    flips = [r for r in report["rows"] if r["winner_flip"]]
    assert len(flips) >= 1, (
        f"PHASE 2 COUNTER-TOGGLE FAIL: 0 winner flips across "
        f"{report['n_matchups']} RPS matchups. Counter never flipped a "
        f"battle — the +40% bonus can't overcome raw stat gaps in any "
        f"cell. Increase counter bonus or match stats closer."
    )


def test_all_three_rps_tags_present_v1(report) -> None:
    """Every canonical RPS tag (anti_cav, anti_ranged, anti_infantry)
    must be probed. Regression guard against a future edit dropping
    a matchup from the sim without notice."""
    tags = {r["counter_tag"] for r in report["rows"]}
    expected = {"anti_cav", "anti_ranged", "anti_infantry"}
    assert tags == expected, (
        f"PHASE 2 SIM SHAPE FAIL: RPS tags probed = {tags}, expected {expected}"
    )


def test_report_shape_stable_v1(report) -> None:
    assert report.get("schema") == "phase2_decision_certification_v1"
    assert isinstance(report.get("rows"), list) and len(report["rows"]) == 3
    for r in report["rows"]:
        for k in ("label", "counter_tag", "on", "off",
                  "winner_flip", "loss_delta_pct", "counter_driven"):
            assert k in r, f"row {r.get('label')} missing key {k!r}"
        for slot in ("on", "off"):
            assert set(r[slot].keys()) >= {"winner", "loss_pct", "reason"}
    for k in ("n_matchups", "n_winner_flips", "n_counter_driven"):
        assert k in report
