"""LOCK (Phase 5 VILLAGE, 2026-07-30) — the wall (and by extension
building priority) materially shapes battle survivability.

Owner brief 2026-07-30 (root-first combat rebuild): budovy řídí
bojová rozhodnutí. Wall/scout_hut/workshop/forge/research_lab
dávají obranné a taktické možnosti co rozhodují o přežití Fáze-1
hrozby a výhře Fáze-2 bojů.

Root diagnosis (pre-Phase-5): _WALL_DEF_PER_LEVEL = 2 made the wall
invisible in Phase 1 sim — walled tut scenario showed same losses
as un-walled. "Build a wall" was a resource sink, not a tactical
decision.

Phase 5 change (defense_rules_v1.py): _WALL_DEF_PER_LEVEL 2 → 5.
Wall lv 3 = +15 def (equivalent to 15 extra militia defenders).
Building the wall is now a real defensive investment competing
against economy/military priorities.

Invariants pinned:
  1. Wall lv 5 reduces defender troop loss by ≥ 15 percentage
     points vs wall lv 0 (same attacker, same defender troops).
  2. Wall level increase is monotone in defender survival — higher
     wall never HURTS the defender.
  3. Wall doesn't make the defender unbeatable — even at max sim
     level, a 20-militia attacker still wins the fight (this is
     Phase 1's stakes invariant: prepared prep is a bleed, not a
     free auto-win).
  4. Report shape stable.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase5_village_certification_v1 import certify
    return certify()


def _row(report: dict, wall_lv: int) -> dict:
    for r in report["rows"]:
        if r["wall_level"] == wall_lv:
            return r
    raise AssertionError(f"phase 5 report missing wall_lv={wall_lv}")


def test_wall_measurably_reduces_defender_loss_v1(report) -> None:
    """Wall lv 5 must reduce defender loss_pct by ≥ 15pp vs wall lv 0.
    Below that, the wall reads as decoration."""
    r0 = _row(report, 0)
    r5 = _row(report, 5)
    delta = int(r0["def_loss_pct"]) - int(r5["def_loss_pct"])
    assert delta >= 15, (
        f"PHASE 5 WALL FAIL: wall lv 5 only reduced defender loss by {delta}pp "
        f"(wall_0={r0['def_loss_pct']}%, wall_5={r5['def_loss_pct']}%). "
        f"Below 15pp the wall isn't a real defensive investment — "
        f"_WALL_DEF_PER_LEVEL may have been reverted or the battle math "
        f"stopped consuming it."
    )


def test_wall_level_is_monotone_in_defender_survival_v1(report) -> None:
    """As wall level goes up, defender loss_pct must never INCREASE.
    If it does, some non-linearity was introduced that punishes the
    higher-investment build."""
    sorted_rows = sorted(report["rows"], key=lambda r: r["wall_level"])
    for prev, curr in zip(sorted_rows, sorted_rows[1:]):
        assert int(curr["def_loss_pct"]) <= int(prev["def_loss_pct"]), (
            f"PHASE 5 MONOTONICITY FAIL: wall lv {curr['wall_level']} lost "
            f"{curr['def_loss_pct']}% but wall lv {prev['wall_level']} lost "
            f"{prev['def_loss_pct']}%. Higher wall must not increase defender "
            f"losses."
        )


def test_wall_is_not_a_hard_gate_v1(report) -> None:
    """Even at the highest sim wall level, a 20-militia attacker still
    wins. The wall reduces cost, not viability — Phase 1's stakes
    contract says prep is a bleed, never a free auto-win."""
    for r in report["rows"]:
        assert r["winner"] == "attacker", (
            f"PHASE 5 STAKES CONFLICT: wall lv {r['wall_level']} flipped the "
            f"winner to {r['winner']}. Wall is a defensive buff, not an "
            f"auto-defense gate — a determined attacker (20 militia) should "
            f"still win this fight."
        )


def test_report_shape_stable_v1(report) -> None:
    assert report.get("schema") == "phase5_village_certification_v1"
    assert isinstance(report.get("rows"), list) and len(report["rows"]) >= 4
    for r in report["rows"]:
        for k in ("wall_level", "winner", "atk_loss_pct", "def_loss_pct",
                  "atk_start", "def_start", "atk_lost", "def_lost"):
            assert k in r, f"Phase 5 row missing key {k!r}"
