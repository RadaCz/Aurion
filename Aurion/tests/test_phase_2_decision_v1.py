"""LOCK (Phase 2 COMBAT = DECISION v2, 2026-07-30) — wrong comp per
enemy is FELT-BAND punished, not just pp-nudged. Owner strengthen:
"číslo musí bolet, ne jen být menší" — the Phase 1 escalation lesson
transplanted to combat.

Owner brief 2026-07-30:
    Rozhodnutí váží — proti danému nepříteli SPRÁVNÁ composice/taktika
    vyhraje levně a ŠPATNÁ prohraje/krvácí. Wrong comp NENÍ jen o
    chlup horší — musí bolet, viditelně, per enemy.

    "Wrong comp je o 25pp horší" nesmí znamenat abstraktní skóre —
    musí znamenat win→loss, cheap→heavy, něco co hráč UCÍTÍ.

v1 (Phase 2 first ship) checked (comp, tactic) pair variance only —
missed that `archer_heavy` was best across ALL enemies (dominant
composition just with rotating tactics on top). v2 (this) checks the
composition axis specifically and pins on VERDICT BAND swings, not
pp deltas.

Invariants:
  1. No dominant (comp, tactic) cell across enemies (v1 pin preserved).
  2. For each enemy: worst COMPOSITION's verdict band is MEANINGFULLY
     worse than best COMPOSITION's verdict band — rank_delta >= 2 on
     the 6-band scale (WIN_CHEAP=0, WIN_COSTLY=1, WIN_PYRRHIC=2,
     LOSS_LIGHT=3, LOSS_HEAVY=4, LOSS_ROUT=5). Delta 2 = felt swing
     (e.g. WIN_CHEAP -> WIN_PYRRHIC, or WIN_COSTLY -> LOSS_HEAVY).
  3. For each enemy: at least one composition reaches WIN_CHEAP or
     WIN_COSTLY (game is winnable if the player picks right).
  4. Distinct best cells across enemies >= 2 (RPS shape).
  5. Report shape stable.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase2_decision_certification_v1 import certify
    return certify()


def test_no_dominant_strategy_across_enemies_v1(report) -> None:
    """v1 pin preserved — no single (comp, tactic) cell wins every enemy."""
    assert report["dominant_strategy"] is False, (
        f"PHASE 2 DECISION FAIL: a single (comp,tactic) cell is best against every "
        f"enemy → the decision is a wash. distinct_best_cells="
        f"{report['distinct_best_cells']}"
    )


def test_at_least_two_distinct_best_cells_v1(report) -> None:
    cells = list(report["distinct_best_cells"])
    assert len(cells) >= 2, (
        f"PHASE 2 DECISION FAIL: only {len(cells)} distinct best cell across the "
        f"enemy roster ({cells}). The player's enemy read is meaningless if the "
        f"same cell always wins."
    )


def test_wrong_comp_per_enemy_is_felt_band_punished_v1(report) -> None:
    """v2 core invariant: for each enemy, worst COMPOSITION must be at
    least TWO verdict bands worse than best COMPOSITION. Owner:
    'wrong comp je o 25pp horší' translated to felt outcome — must
    cross win-cheap→win-pyrrhic OR win→loss, not just move a pp."""
    for enemy, s in report["per_enemy"].items():
        delta = int(s["comp_rank_delta"])
        best = s["best_comp"]["composition"]
        worst = s["worst_comp"]["composition"]
        assert delta >= 2, (
            f"PHASE 2 PUNISHMENT FAIL: enemy {enemy} — best comp {best} "
            f"(rank {s['best_comp']['verdict_rank']}) vs worst comp {worst} "
            f"(rank {s['worst_comp']['verdict_rank']}) rank_delta={delta}. "
            f"Below 2 bands the wrong-comp is a shrug, not a real cost — the "
            f"'wrong choice bolí' invariant fails. Player who brings the wrong "
            f"army must actually LOSE or bleed heavily, not just score marginally."
        )


def test_every_enemy_has_a_win_cell_v1(report) -> None:
    """Every enemy must be winnable via some (comp, tactic) combo."""
    per_enemy_winnable = {}
    for r in report["rows"]:
        if r["winner"] == "attacker":
            per_enemy_winnable[r["enemy"]] = True
    for enemy in report["enemies"].keys():
        assert per_enemy_winnable.get(enemy, False), (
            f"PHASE 2 DECISION FAIL: no attacker-win cell for enemy={enemy}. "
            f"Unwinnable enemy = game-broken."
        )


def test_every_enemy_has_a_cheap_or_costly_win_cell_v1(report) -> None:
    """The BEST choice per enemy must reach at least WIN_COSTLY (not
    WIN_PYRRHIC). Otherwise 'right choice' still costs 60%+ troops =
    always feels bad regardless of picking well."""
    for enemy, s in report["per_enemy"].items():
        best_verdict = s["best_cell"]["verdict"]
        assert best_verdict in ("WIN_CHEAP", "WIN_COSTLY"), (
            f"PHASE 2 REWARD FAIL: best cell for enemy={enemy} is {best_verdict} — "
            f"even the RIGHT choice bleeds heavily. Right choice should reward "
            f"the player with a cheap or costly win, not a pyrrhic one."
        )


def test_report_shape_stable_v1(report) -> None:
    assert report.get("schema") == "phase2_decision_certification_v1"
    assert isinstance(report.get("rows"), list) and len(report["rows"]) >= 12
    assert isinstance(report.get("per_enemy"), dict) and report["per_enemy"]
    assert isinstance(report.get("enemies"), dict) and \
        set(report["enemies"].keys()) == {"INFANTRY_HORDE", "RANGED_KEEP", "CAVALRY_HORDE"}, (
        "Phase 2 v2 expects 3 enemy archetypes: INFANTRY_HORDE, RANGED_KEEP, "
        "CAVALRY_HORDE (added in v2)"
    )
    for enemy, s in report["per_enemy"].items():
        for slot in ("best_cell", "worst_cell", "best_comp", "worst_comp"):
            assert slot in s
        assert "comp_rank_delta" in s
        assert "spread_pct" in s
    # content_note is present so the reader sees the tiered-stat balance follow-up.
    assert "content_note" in report and "Follow-up phase" in report["content_note"]
