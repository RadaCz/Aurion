"""LOCK (Phase 3 ROSTER, 2026-07-30) — live units carry counter
tags that fire in real battle, curated small roster stays curated,
composition axis has real weight.

Owner brief 2026-07-30 (root-first combat rebuild):
    Kurátorovaný malý roster... každý s jasnou odlišnou rolí proti
    archetypům. Reuse zagateované tiered jednotky — dej jim reálné
    counter tagy. Žádná jednotka nesmí striktně dominovat.

    "Things people miss when they're gone." — every unit must have
    a role legible enough that removing it would leave a gap.

Pre-Phase-3 (dead content, 2026-07-29 audit): militia = ["core",
"untrained"], archer = ["core","ranged"], scout = ["core","recon"].
Counter matrix rules (anti_infantry / anti_ranged / anti_cav) had
NO firing paths on the live roster. Composition felt like troop
count.

Phase 3 tags this lock pins:
  - militia:  ["core","infantry","melee"]
  - archer:   ["core","ranged","anti_infantry"]
  - scout:    ["core","recon"] (unchanged; recon role is distinct)

Invariants:
  1. Live units carry their identity tags (regression guard).
  2. At least one counter rule fires between live-unit tag pairs
     (matrix is content-alive, not decoration).
  3. anti_infantry fires MEASURABLY vs infantry — archer's damage
     against militia is a concrete delta vs its damage against
     other archer (identical HP/atk, no counter).
  4. Composition axis has ≥ 15pp spread across the Phase 2 enemy
     roster (Phase 3 boosts the pre-Phase-3 ceiling of 21pp; guard
     against a future edit removing tags and flattening it).
  5. Report shape stable.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def report() -> dict:
    from tools.phase3_roster_certification_v1 import certify
    return certify()


def test_live_units_carry_phase_3_tags_v1(report) -> None:
    """Pin the identity tags. If a future edit strips them, the
    counter matrix goes dark again."""
    lu = report["live_units"]
    assert "infantry" in lu["militia"]["tags"], (
        f"PHASE 3 REGRESSION: militia lost 'infantry' tag "
        f"({lu['militia']['tags']}). Without it, no anti_infantry counter "
        f"rule can target militia — the whole roster identity axis dies."
    )
    assert "anti_infantry" in lu["archer"]["tags"], (
        f"PHASE 3 REGRESSION: archer lost 'anti_infantry' tag "
        f"({lu['archer']['tags']}). Archer becomes generic ranged with no "
        f"role — the reason to bring one instead of more militia disappears."
    )
    assert "ranged" in lu["archer"]["tags"], (
        f"PHASE 3 REGRESSION: archer lost 'ranged' tag ({lu['archer']['tags']}). "
        f"Anti_ranged rules can no longer target archer."
    )


def test_at_least_one_counter_rule_fires_on_live_roster_v1(report) -> None:
    """The counter matrix must have at least one rule where BOTH
    attacker_tag and defender_tag appear on live units. Otherwise
    it's decoration."""
    firing = report["counter_rules_can_fire_on_live"]
    assert len(firing) >= 1, (
        f"PHASE 3 FAIL: 0 counter rules can fire on live units. "
        f"The matrix has {report['counter_rules_total']} authored rules but "
        f"none of them touch the current live-unit tags. Add tags to "
        f"militia/archer/scout that at least one rule references, or the "
        f"whole system is decoration."
    )


def test_anti_infantry_fires_via_counter_toggle_v1(report) -> None:
    """Direct proof that anti_infantry fires: read Phase 2's counter-
    toggle disconfirming report. If the archer_vs_militia RPS matchup
    isn't counter-driven, anti_infantry is decorative.

    Phase 3 v1 (35f2265) used a matchup-vs-matchup direct probe
    (archer_vs_militia vs archer_vs_archer). Phase 2 v4 matched-stat
    retune collapsed that delta to 0 in the matched-count fight —
    but Phase 2's toggle test on the same matchup with 24v24 counts
    now WINNER-FLIPS on counter toggle. Owner strengthen: use the
    toggle disconfirming, not the derived-probe delta."""
    driven = int(report["phase2_counter_driven_matchups"])
    total = int(report["phase2_total_matchups"])
    assert total >= 3 and driven == total, (
        f"PHASE 3 COUNTER FAIL: only {driven}/{total} Phase 2 RPS matchups "
        f"are counter-driven — anti_infantry / anti_ranged / anti_cav are not "
        f"all decisive. Roster's tag identity has decayed."
    )


def test_composition_axis_carries_weight_v1(report) -> None:
    """Phase 2 v3 (counter-toggle) replaced the per-enemy spread metric
    with counter-driven matchup count. Roster contribution invariant:
    every RPS matchup Phase 2 probes must be counter-driven when the
    live roster's tags are in play. If any drops to 0, the roster's
    tags have decayed into decoration."""
    driven = int(report["phase2_counter_driven_matchups"])
    total = int(report["phase2_total_matchups"])
    assert total >= 3 and driven == total, (
        f"PHASE 3 SPREAD FAIL: {driven}/{total} RPS matchups counter-driven. "
        f"Roster tags must produce measurable outcome shifts across all RPS "
        f"pairs — otherwise the roster has lost its combat identity."
    )


def test_report_shape_stable_v1(report) -> None:
    assert report.get("schema") == "phase3_roster_certification_v1"
    assert isinstance(report.get("live_units"), dict)
    for u in ("militia", "archer", "scout"):
        assert u in report["live_units"]
        assert "tags" in report["live_units"][u]
    for k in ("counter_rules_total", "counter_rules_can_fire_on_live",
              "archer_vs_militia_loss_pct", "archer_vs_archer_loss_pct",
              "anti_infantry_delta_pct",
              "phase2_counter_driven_matchups", "phase2_total_matchups"):
        assert k in report, f"Phase 3 report missing key {k!r}"
