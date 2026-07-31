"""Phase 7 COMBAT self-certification — the deterministic
"fun-conditions" harness. Composes the five phase certs into one
top-level verdict: does combat pass the "things people miss when
they're gone" bar?

Owner brief 2026-07-30 (root-first combat rebuild, Phase 7):
    Postav jeden deterministický "fun-conditions" harness (jako
    D5), co bez člověka dokáže:
      1. Stakes: ignorovaná hrozba měřitelně stojí; příprava ji
         odvrátí.
      2. Rozhodnutí váží: správná vs špatná composice/taktika/
         hrdina = jasně odlišný výsledek.
      3. Roster: RPS drží, žádný dominantní unit/strategie.
      4. Hrdina: schopnost/třída/build mění výsledky.
      5. Žádná degenerace: žádný trivial auto-win ani faceroll.

Method: compose the five per-phase certs (Phase 1-5) and derive
five top-level PASS/FAIL invariants from their contents. Every cert
is deterministic — same inputs -> same top-level verdict.

Phase 6 (UI) isn't a math phase, but its live wires are asserted by
test_phase_6_ui_v1 in the regular test lane.

Usage:
    python -m tools.phase7_combat_certification_v1 [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List


def _pass(inv: str, detail: str = "") -> Dict[str, Any]:
    return {"invariant": inv, "verdict": "PASS", "detail": detail}


def _fail(inv: str, detail: str) -> Dict[str, Any]:
    return {"invariant": inv, "verdict": "FAIL", "detail": detail}


def certify_stakes() -> Dict[str, Any]:
    from tools.phase1_stakes_certification_v1 import certify as p1
    r = p1()
    ignored = [row for row in r["rows"] if row["label"].endswith("_ignored")]
    prepared = [row for row in r["rows"] if row["label"].endswith(("_prepared", "_walled"))]

    ig_heavy = all(row["verdict"] == "HEAVY_COST" for row in ignored)
    ig_bldg = all(row["buildings_damaged"] >= 1 for row in ignored)
    pr_light = all(row["verdict"] == "LIGHT_COST" for row in prepared)
    pr_no_bldg = all(row["buildings_damaged"] == 0 for row in prepared)

    if not (ig_heavy and ig_bldg):
        return _fail("stakes.ignored_hurts",
                     f"IGNORED rows: {[(r['label'], r['verdict'], r['buildings_damaged']) for r in ignored]}")
    if not (pr_light and pr_no_bldg):
        return _fail("stakes.prep_reduces",
                     f"PREPARED rows: {[(r['label'], r['verdict'], r['buildings_damaged']) for r in prepared]}")
    return _pass("stakes.ignored_hurts_prep_reduces",
                 f"{len(ignored)} ignored -> HEAVY, {len(prepared)} prepared -> LIGHT")


def certify_decision() -> Dict[str, Any]:
    from tools.phase2_decision_certification_v1 import certify as p2
    r = p2()
    # v3 counter-toggle disconfirming: every RPS matchup must be counter-driven.
    not_driven = [x for x in r["rows"] if not x["counter_driven"]]
    if not_driven:
        return _fail("decision.counter_driven",
                     f"{len(not_driven)}/{r['n_matchups']} RPS matchups identical "
                     f"ON vs OFF — raw stats decided, not tags")
    if int(r["n_winner_flips"]) < 1:
        return _fail("decision.winner_flip",
                     f"0 winner flips across {r['n_matchups']} matchups")
    return _pass("decision.counters_drive_outcome",
                 f"{r['n_counter_driven']}/{r['n_matchups']} RPS matchups counter-"
                 f"driven, {r['n_winner_flips']} winner flips")


def certify_roster() -> Dict[str, Any]:
    from tools.phase3_roster_certification_v1 import certify as p3
    r = p3()
    firing = r["counter_rules_can_fire_on_live"]
    if not firing:
        return _fail("roster.counter_matrix_alive", "0 counter rules fire on live roster")
    # Phase 2 v4 (matched-stat retune) invalidates archer_vs_militia as a
    # counter-magnitude probe — with matched stats + mutual annihilation
    # in the matched-count fight the raw loss% doesn't distinguish. Rely
    # on Phase 2's counter-toggle disconfirming count (which now covers
    # anti_infantry properly) as the roster contribution measure.
    counter_driven = int(r.get("phase2_counter_driven_matchups") or 0)
    total = int(r.get("phase2_total_matchups") or 0)
    if total < 1 or counter_driven < total:
        return _fail("roster.tags_shift_outcome",
                     f"only {counter_driven}/{total} RPS matchups counter-driven — "
                     f"one or more roster tags is decorative")
    return _pass("roster.counters_fire_and_shift",
                 f"{len(firing)} rules fire on live roster, "
                 f"{counter_driven}/{total} Phase 2 RPS matchups counter-driven")


def certify_hero() -> Dict[str, Any]:
    from tools.phase4_hero_certification_v1 import certify as p4
    r = p4()
    banner = r["banner_major_cast"]
    siphon = r["siphon_food_cast"]
    skipped = r["banner_no_item_skipped"]
    if "BANNER_RESOLVE_MAJOR" not in banner["spells_cast"]:
        return _fail("hero.spell_casts", f"banner_major did not cast: {banner['spells_cast']}")
    if "SIPHON_FOOD" not in siphon["spells_cast"] or int(siphon["food_drained"]) < 25:
        return _fail("hero.spell_effects",
                     f"siphon drained only {siphon['food_drained']} food; cast={siphon['spells_cast']}")
    if "BANNER_RESOLVE_MAJOR" in skipped["spells_cast"]:
        return _fail("hero.gate_holds", "spell cast without required item — gate broken")
    return _pass("hero.spells_fire_and_gate",
                 f"banner cast on item, siphon drained {siphon['food_drained']} food, gate holds")


def certify_village() -> Dict[str, Any]:
    from tools.phase5_village_certification_v1 import certify as p5
    r = p5()
    rows = r["rows"]
    w0 = next(x for x in rows if x["wall_level"] == 0)
    w5 = next(x for x in rows if x["wall_level"] == 5)
    delta = int(w0["def_loss_pct"]) - int(w5["def_loss_pct"])
    if delta < 15:
        return _fail("village.wall_matters",
                     f"wall lv5 vs lv0 def_loss delta only {delta}pp")
    winners = {row["winner"] for row in rows}
    if winners != {"attacker"}:
        return _fail("village.wall_not_hard_gate",
                     f"wall flipped a battle: winners={winners}")
    return _pass("village.wall_shifts_survival",
                 f"wall lv5 -> lv0 def_loss delta {delta}pp, buff not gate")


def certify_no_degeneration() -> Dict[str, Any]:
    """Meta: even a counter-blessed attacker pays for the win. The RPS
    matchups shouldn't be free — every winning cell should cost at
    least a few troops, or the winning side has a broken auto-win."""
    from tools.phase2_decision_certification_v1 import certify as p2
    r = p2()
    for row in r["rows"]:
        on = row["on"]
        if on["winner"] == "attacker" and int(on["loss_pct"]) < 4:
            return _fail("no_degeneration.no_trivial_win",
                         f"{row['label']} attacker wins at {on['loss_pct']}% loss — faceroll")
    win_losses = [int(row["on"]["loss_pct"]) for row in r["rows"]
                  if row["on"]["winner"] == "attacker"]
    lo = min(win_losses) if win_losses else 100
    return _pass("no_degeneration.every_win_bleeds",
                 f"min winning-cell loss across RPS matchups: {lo}%")


def certify() -> Dict[str, Any]:
    verdicts: List[Dict[str, Any]] = [
        certify_stakes(),
        certify_decision(),
        certify_roster(),
        certify_hero(),
        certify_village(),
        certify_no_degeneration(),
    ]
    passed = sum(1 for v in verdicts if v["verdict"] == "PASS")
    failed = [v for v in verdicts if v["verdict"] == "FAIL"]
    overall = "PASS" if not failed else "FAIL"
    return {
        "schema": "phase7_combat_certification_v1",
        "overall": overall,
        "passed_count": passed,
        "total_count": len(verdicts),
        "verdicts": verdicts,
        "failures": failed,
    }


def _print(report: Dict[str, Any]) -> None:
    print(f"# Phase 7 COMBAT certification (schema={report['schema']})")
    print(f"OVERALL: {report['overall']}   ({report['passed_count']}/{report['total_count']} invariants pass)")
    print()
    for v in report["verdicts"]:
        mark = "OK  " if v["verdict"] == "PASS" else "FAIL"
        print(f"  [{mark}] {v['invariant']:44s} {v['detail']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    report = certify()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print(report)
    return 0 if report["overall"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
