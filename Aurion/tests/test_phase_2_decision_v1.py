"""LOCK (Phase 2 COMBAT = DECISION v4, 2026-07-30) — BOTH invariants
must hold simultaneously:
    (a) counter-toggle disconfirming — countery are the PROXIMATE
        CAUSE of RPS outcome (owner's v3 call).
    (b) full-matrix no-dominant — in real play, no composition wins
        against every enemy (owner's v4 call: "vrať full-matrix
        test — VEDLE counter-toggle, ne místo něj. Musí platit OBA
        invarianty naráz.").

Owner strengthen 2026-07-30 (Phase 2 v3 partial-pass verdict):
    "Full-matrix test zmizel. v3 testuje jen 3 vybrané kanonické
    matchupy + toggle. Ten test z v2, co kontroloval celou
    comp×enemy matici na dominanci (a nechal se nachytat), byl
    NAHRAZEN, ne opraven. Takže v3 dokazuje 'countery fungují v
    párech, co jsem navrhl, aby fungovaly' — ale nedokazuje
    'v reálné hře není dominantní composice'."

v1 (4968b0e): only comp×tactic variance check — missed dominant
comp (archer_heavy).
v2 (01b0f3b): felt-band swing — false pass, measured raw stats.
v3 (7898ab9): counter-toggle disconfirming — real but half. Missing
full-matrix.
v4 (this): counter-toggle AND full-matrix TOGETHER.

Also: owner spotted archer at 4000 stat budget vs all other units at
3000, and toggled archer_vs_militia showed NO flip (archer was
beating militia by raw budget, not counter). Fix: archer retuned to
3000 budget (2000/1000). skirmisher retuned to 1900/1100 (matched
budget). Toggle result post-retune: 3/3 winner flips.

Invariants:
  1. Counter-toggle: every RPS matchup is counter-driven (flip OR
     >=15pp delta). (v3 pin.)
  2. Counter-toggle: at least 1 winner flip. (v3 pin.)
  3. Full-matrix: no dominant composition (single comp best across
     every enemy). Restored from v2 with fix.
  4. Full-matrix: >= 2 distinct best comps across enemies (RPS
     shape, not decoration).
  5. Full-matrix: every enemy has at least one winning composition
     (game winnable).
  6. Full-matrix: every enemy has at least one comp that LOSES
     (wrong choice is punished — owner's felt-swing carried forward).
  7. Report shape stable.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase2_decision_certification_v1 import certify
    return certify()


# ── counter-toggle invariants (v3) ────────────────────────────────

def test_every_rps_matchup_is_counter_driven_v1(report) -> None:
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
    flips = [r for r in report["rows"] if r["winner_flip"]]
    assert len(flips) >= 1, (
        f"PHASE 2 COUNTER-TOGGLE FAIL: 0 winner flips across "
        f"{report['n_matchups']} RPS matchups."
    )


def test_all_three_rps_tags_present_v1(report) -> None:
    tags = {r["counter_tag"] for r in report["rows"]}
    expected = {"anti_cav", "anti_ranged", "anti_infantry"}
    assert tags == expected, (
        f"PHASE 2 SIM SHAPE FAIL: RPS tags probed = {tags}, expected {expected}"
    )


# ── full-matrix invariants (v4 restored + fixed) ──────────────────

def test_no_dominant_composition_across_matrix_v1(report) -> None:
    """No single composition may be best against EVERY enemy in the
    full matrix. If one dominates, the RPS is a wash — same failure
    mode as v2's archer_heavy."""
    fm = report["full_matrix"]
    assert fm["dominant_composition"] is False, (
        f"PHASE 2 FULL-MATRIX FAIL: composition {fm['distinct_best_comps']} "
        f"is best against every enemy — dominant strategy, no meaningful "
        f"choice. Rebalance stats or bump counters until best-comp varies."
    )


def test_at_least_two_distinct_best_comps_v1(report) -> None:
    fm = report["full_matrix"]
    distinct = list(fm["distinct_best_comps"])
    assert len(distinct) >= 2, (
        f"PHASE 2 FULL-MATRIX FAIL: only {len(distinct)} distinct best "
        f"composition across enemies ({distinct}). Enemy read is meaningless "
        f"if the same comp always wins."
    )


def test_every_enemy_has_a_winning_comp_v1(report) -> None:
    """Game must be winnable against every enemy via some composition."""
    fm = report["full_matrix"]
    for e, s in fm["per_enemy"].items():
        assert int(s["n_winning_comps"]) >= 1, (
            f"PHASE 2 GAME-BROKEN FAIL: enemy {e} has 0 winning comps — "
            f"impossible to beat, game unwinnable at this matchup."
        )


def test_every_enemy_has_a_losing_comp_v1(report) -> None:
    """Owner's felt-swing principle: for each enemy, at least one comp
    must LOSE — otherwise wrong-choice is a shrug, not a real cost.
    (In v2's false-pass, archer_heavy WON against every enemy just
    at different loss %s — no comp was actually punished with a loss.)"""
    fm = report["full_matrix"]
    for e, s in fm["per_enemy"].items():
        worst = s["worst"]
        assert worst["winner"] != "attacker", (
            f"PHASE 2 NO-PUNISHMENT FAIL: enemy {e} — every composition "
            f"wins (worst still att). No comp is punished by choosing "
            f"wrong — matchup has no real decision weight. Worst cell: "
            f"{worst}."
        )


def test_report_shape_stable_v1(report) -> None:
    assert report.get("schema") == "phase2_decision_certification_v1"
    assert isinstance(report.get("rows"), list) and len(report["rows"]) == 3
    for r in report["rows"]:
        for k in ("label", "counter_tag", "on", "off",
                  "winner_flip", "loss_delta_pct", "counter_driven"):
            assert k in r, f"row missing key {k!r}"
    fm = report.get("full_matrix") or {}
    assert isinstance(fm.get("matrix"), list) and len(fm["matrix"]) >= 9
    assert isinstance(fm.get("per_enemy"), dict) and fm["per_enemy"]
    assert "dominant_composition" in fm
    assert "distinct_best_comps" in fm
    for k in ("n_matchups", "n_winner_flips", "n_counter_driven"):
        assert k in report
