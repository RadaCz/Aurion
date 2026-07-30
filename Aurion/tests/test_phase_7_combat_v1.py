"""LOCK (Phase 7 COMBAT, 2026-07-30) — the fun-conditions harness.
Composes all 5 per-phase certs and asserts every top-level combat
invariant simultaneously. If any one fails, "combat is a game"
regresses.

Owner brief 2026-07-30 (root-first combat rebuild): "things people
miss when they're gone" — every axis of decision must carry weight.
This test is the meta-guard.

Invariants (all pinned as PASS in the composite report):
  1. stakes.ignored_hurts_prep_reduces
     — Phase 1: ignored retaliation = HEAVY_COST, prepared = LIGHT_COST.
  2. decision.choice_shifts_outcome
     — Phase 2: no dominant strategy, per-enemy spread >= 10pp.
  3. roster.counters_fire_and_shift
     — Phase 3: >=1 counter rule fires on live units; anti_infantry
       measurable delta >= 10pp.
  4. hero.spells_fire_and_gate
     — Phase 4: spells cast on valid gate, skip on missing item,
       siphon drains >=25 food.
  5. village.wall_shifts_survival
     — Phase 5: wall lv5 vs lv0 def_loss delta >=15pp; wall doesn't
       flip winner (buff not gate).
  6. no_degeneration.every_win_bleeds
     — Phase 7 meta: even the best cell in Phase 2's decision matrix
       costs >=5% attacker losses. No faceroll cell.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase7_combat_certification_v1 import certify
    return certify()


def test_phase_7_overall_pass_v1(report) -> None:
    """The composite harness must report OVERALL: PASS. If it drops
    to FAIL, at least one phase's core invariant regressed."""
    assert report["overall"] == "PASS", (
        f"PHASE 7 OVERALL FAIL — combat regressed at:\n  " +
        "\n  ".join(f"{f['invariant']}: {f['detail']}" for f in report["failures"])
    )


def test_all_six_invariants_present_v1(report) -> None:
    """Meta-guard: don't let a future edit remove one of the six
    axes from the harness. Every phase must contribute."""
    verdicts = {v["invariant"].split(".")[0] for v in report["verdicts"]}
    expected = {"stakes", "decision", "roster", "hero", "village", "no_degeneration"}
    assert verdicts == expected, (
        f"PHASE 7 SHAPE FAIL: axes = {verdicts}, expected {expected}"
    )


def test_report_shape_stable_v1(report) -> None:
    assert report.get("schema") == "phase7_combat_certification_v1"
    assert report.get("overall") in ("PASS", "FAIL")
    assert isinstance(report.get("verdicts"), list) and len(report["verdicts"]) == 6
    for v in report["verdicts"]:
        assert v.get("verdict") in ("PASS", "FAIL")
        assert "invariant" in v and "detail" in v
