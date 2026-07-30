"""LOCK (Phase 2 COMBAT = DECISION, 2026-07-30) — player's tactic +
composition choice measurably steers the battle outcome.

Owner brief 2026-07-30 (root-first combat rebuild):
    "Souboj = ROZHODNUTÍ. Před každým bojem hráč vidí složení nepřítele
    a volí composici armády + taktiku + akci hrdiny + gear. Špatná
    volba = prohra/krvácí, správná = výhra s malými ztrátami."

    Self-cert: sim proves that proti danému nepříteli, správná
    composice/taktika vyhraje levně a špatná prohraje/krvácí — no
    auto-win regardless of choice.

This lock pins observed bands from
`tools.phase2_decision_certification_v1.certify()`:

  1. No dominant strategy across all enemies (RPS holds).
  2. Per-enemy spread ≥ 10 pp between best and worst cell.
  3. At least 2 distinct "best cells" across the enemy roster.
  4. Best cell's atk_loss_pct is measurably lower than worst.
  5. Every enemy has a WIN cell (game is winnable if played right).
  6. Report shape stable.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase2_decision_certification_v1 import certify
    return certify()


def test_no_dominant_strategy_across_enemies_v1(report) -> None:
    """RPS invariant: no single (composition, tactic) pair is the best
    choice against EVERY enemy archetype. If a single cell wins all
    three enemies, "decision" degenerates into "pick that cell,
    always" — a wash.
    """
    assert report["dominant_strategy"] is False, (
        f"PHASE 2 DECISION FAIL: a single (comp,tactic) cell is best against every "
        f"enemy → the decision is a wash. distinct_best_cells="
        f"{report['distinct_best_cells']}"
    )


def test_at_least_two_distinct_best_cells_v1(report) -> None:
    """Across the enemy roster, at least two different (comp, tactic)
    pairs must win their matchup. Otherwise the enemy read has no
    effect on what the player should bring."""
    cells = list(report["distinct_best_cells"])
    assert len(cells) >= 2, (
        f"PHASE 2 DECISION FAIL: only {len(cells)} distinct best cell across the "
        f"enemy roster ({cells}). The player's enemy read is meaningless if the "
        f"same cell always wins."
    )


def test_per_enemy_spread_is_meaningful_v1(report) -> None:
    """For every enemy, the best cell's atk_loss_pct is at least 10
    percentage points lower than the worst cell's. Below that the
    player can't feel the difference between choices."""
    for enemy, summ in report["per_enemy"].items():
        spread = int(summ["spread_pct"])
        assert spread >= 10, (
            f"PHASE 2 DECISION FAIL: enemy {enemy} spread={spread}pp between best "
            f"({summ['best']}) and worst ({summ['worst']}). Below 10pp the choice "
            f"is a shrug — need tactic/composition magnitude retune."
        )


def test_every_enemy_has_a_win_cell_v1(report) -> None:
    """A game with an unwinnable enemy is degenerate. Every enemy in
    the roster must have at least one (comp, tactic) cell that
    ATTACKER wins — the player CAN find a right answer."""
    per_enemy_winnable: dict[str, bool] = {}
    for r in report["rows"]:
        if r["winner"] == "attacker":
            per_enemy_winnable[r["enemy"]] = True
    for enemy in report["enemies"].keys():
        assert per_enemy_winnable.get(enemy, False), (
            f"PHASE 2 DECISION FAIL: no attacker-win cell for enemy={enemy}. "
            f"Unwinnable enemy = game-broken."
        )


def test_best_cost_strictly_below_worst_v1(report) -> None:
    """For every enemy, best cell loss% is STRICTLY less than worst.
    Equal = axis had no signal — decision is decoration."""
    for enemy, summ in report["per_enemy"].items():
        b = int(summ["best"]["atk_loss_pct"])
        w = int(summ["worst"]["atk_loss_pct"])
        assert b < w, (
            f"PHASE 2 DECISION FAIL: enemy {enemy} best_loss={b} not < worst_loss={w}. "
            f"Equal band = flat decision axis."
        )


def test_report_shape_stable_v1(report) -> None:
    """Guard against silent format drift."""
    assert report.get("schema") == "phase2_decision_certification_v1"
    assert isinstance(report.get("rows"), list) and len(report["rows"]) >= 12
    assert isinstance(report.get("per_enemy"), dict) and report["per_enemy"]
    for enemy, summ in report["per_enemy"].items():
        assert "best" in summ and "worst" in summ and "spread_pct" in summ
        for slot in ("best", "worst"):
            assert set(summ[slot].keys()) >= {"composition", "tactic", "atk_loss_pct", "verdict"}
