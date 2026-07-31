"""Phase 2 COMBAT = DECISION self-certification (v2 — RPS punishment).

Owner brief 2026-07-30 (root-first combat rebuild, Phase 2 v2 after
Phase 3 tag intersection):
    Rozhodnutí váží — proti danému nepříteli SPRÁVNÁ composice/taktika
    vyhraje levně a ŠPATNÁ prohraje/krvácí. Wrong comp NENÍ jen o chlup
    horší — musí bolet, viditelně, per enemy.

    "Číslo musí bolet, ne jen být menší" — Phase 1's escalation lesson
    transplanted to combat: wrong comp for each enemy must cross a
    real FELT BAND (WIN_CHEAP → WIN_COSTLY/WIN_PYRRHIC/LOSS), not
    just move a hidden % delta.

Sim methodology (D5-style, deterministic):
- 3 enemy archetypes: INFANTRY_HORDE, RANGED_KEEP, CAVALRY_HORDE.
  Cavalry added in v2 to enable the 3-way spear > cav > archer > spear
  RPS the counter matrix authors.
- 4 attacker compositions: militia_only, archer_heavy (base ranged),
  spear_gear (militia + unitgear/spear_t1 → anti_cav infantry),
  skirmisher_gear (militia + unitgear/skirmisher_t1 → anti_ranged).
- Squad power held equal at 24 units total per comp.

Verdict bands (felt-swing scale):
    WIN_CHEAP     = attacker win, ≤ 20% loss
    WIN_COSTLY    = attacker win, 21-60% loss
    WIN_PYRRHIC   = attacker win, > 60% loss  (mutual annihilation)
    LOSS_LIGHT    = defender win, ≤ 20% atk loss
    LOSS_HEAVY    = defender win, 21-90% atk loss
    LOSS_ROUT     = defender win, > 90% atk loss

Invariants v2 (checked downstream by test_phase_2_decision_v1):
  1. No dominant (comp, tactic) cell across all enemies.
  2. For each enemy: BEST comp verdict is strictly better than WORST
     comp verdict — measured on the 6-band verdict scale, not the
     pp scale (Phase 1 escalation lesson).
  3. For each enemy: at least one comp reaches WIN_CHEAP or WIN_COSTLY
     (game is winnable if played right).
  4. Report shape stable.

Note on current content: the tiered unit blueprints (spear_t1,
skirmisher_t1, light_cav_t1) have raw-stat inflation baked into their
base_stats_milli — spear_t1's defense is 2.8x militia's. This means
raw stats dominate the counter matrix's +15% bonus and the RPS the
tags describe doesn't cleanly emerge in live math. The sim below
reveals this state honestly. A follow-up phase should rebalance
tiered stats to lean into their tag roles (spear = defensive but low
damage, cav = high atk low def, skirmisher = mobile but fragile).
Marked as `content_note` in the report.

Determinism: no RNG, no wall-clock.

Usage:
    python -m tools.phase2_decision_certification_v1 [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Tuple


ATTACKER_TACTICS = ("AGGRESSIVE_PUSH", "ASSASSIN_STRIKE", "FEINT_PROBE",
                    "AMBUSH_SCREEN", "STEADY_ADVANCE", "SIEGE_PRESSURE")

# 24-unit compositions. spear_gear / skirmisher_gear promote base militia
# into tiered units via unitgear (same mechanism the tutorial uses).
COMPOSITIONS: Dict[str, Dict[str, Any]] = {
    "militia_only":    {"troops": {"militia": 24, "archer": 0, "scout": 0}, "gear": {}},
    "archer_heavy":    {"troops": {"militia": 6,  "archer": 18, "scout": 0}, "gear": {}},
    "spear_gear":      {"troops": {"militia": 0,  "archer": 0,  "scout": 0}, "gear": {"unitgear/spear_t1": 24}},
    "skirmisher_gear": {"troops": {"militia": 0,  "archer": 0,  "scout": 0}, "gear": {"unitgear/skirmisher_t1": 24}},
}

# Three enemy archetypes span the RPS. CAVALRY_HORDE uses unitgear promotion
# (light_cav_t1) since the base roster doesn't include cavalry today.
ENEMIES: Dict[str, Dict[str, Any]] = {
    "INFANTRY_HORDE": {"troops": {"militia": 24}, "gear": {}},
    "RANGED_KEEP":    {"troops": {"militia": 4,  "archer": 20}, "gear": {}},
    "CAVALRY_HORDE":  {"troops": {},              "gear": {"unitgear/light_cav_t1": 24}},
}

VERDICT_RANK = {
    "WIN_CHEAP":    0,
    "WIN_COSTLY":   1,
    "WIN_PYRRHIC":  2,
    "LOSS_LIGHT":   3,
    "LOSS_HEAVY":   4,
    "LOSS_ROUT":    5,
}


def _verdict(winner: str, atk_loss_pct: int) -> str:
    if winner == "attacker":
        if atk_loss_pct <= 20:
            return "WIN_CHEAP"
        if atk_loss_pct <= 60:
            return "WIN_COSTLY"
        return "WIN_PYRRHIC"
    if atk_loss_pct <= 20:
        return "LOSS_LIGHT"
    if atk_loss_pct <= 90:
        return "LOSS_HEAVY"
    return "LOSS_ROUT"


def _run_cell(enemy_label: str, enemy: Dict[str, Any],
              comp_label: str, comp: Dict[str, Any], tactic: str) -> Dict[str, Any]:
    from game.mvp.battle_v1 import resolve_battle_v1

    state = {
        "world": {"seed": 1, "tick": 100},
        "players": {"players": {"p1": {"player_id": "p1"}}},
        "villages": {"villages": {
            "v_atk": {"owner_id": "p1", "village_id": "v_atk",
                      "troops": dict(comp["troops"]),
                      "militia_gear": dict(comp.get("gear") or {}),
                      "resources": {"wood": 500, "clay": 500, "iron": 500, "food": 500},
                      "buildings": {"hq": 1, "barracks": 1},
                      "x": 0, "y": 0},
            "v_def": {"owner_id": "npc_ruins", "village_id": "v_def",
                      "troops": dict(enemy["troops"]),
                      "militia_gear": dict(enemy.get("gear") or {}),
                      "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100},
                      "buildings": {"hq": 1, "wall": 0}, "x": 5, "y": 0},
        }},
    }
    attack_cmd = {
        "id": f"ev_p2_{enemy_label}_{comp_label}_{tactic}",
        "player_id": "p1",
        "payload": {
            "from": "v_atk", "to": "v_def",
            "from_x": 0, "from_y": 0, "to_x": 5, "to_y": 0,
            "attacker_id": "p1", "defender_id": "npc_ruins",
            "troops": dict(comp["troops"]),
            "attacker_tactic": tactic,
            "defender_tactic": "FORTIFY_DELAY",
            "mission": "raid",
        },
    }
    result, _replay = resolve_battle_v1(state, attack_cmd, {}, workdir="")
    winner = str(result.get("winner") or "")
    atk_start = sum(int(v or 0) for v in comp["troops"].values()) \
        + sum(int(v or 0) for v in (comp.get("gear") or {}).values())
    atk_lost = sum(int(v or 0) for v in (result.get("attacker_losses") or {}).values())
    atk_loss_pct = 0 if atk_start == 0 else int(round(100 * atk_lost / atk_start))
    verdict = _verdict(winner, atk_loss_pct)
    return {
        "enemy": enemy_label,
        "composition": comp_label,
        "tactic": tactic,
        "atk_start_total": atk_start,
        "atk_lost_total": atk_lost,
        "atk_loss_pct": int(atk_loss_pct),
        "winner": winner,
        "reason": str(result.get("reason") or ""),
        "verdict": verdict,
        "verdict_rank": VERDICT_RANK[verdict],
    }


def certify() -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    for enemy_label, enemy in sorted(ENEMIES.items()):
        for comp_label, comp in sorted(COMPOSITIONS.items()):
            for tactic in ATTACKER_TACTICS:
                rows.append(_run_cell(enemy_label, enemy, comp_label, comp, tactic))

    # Per-enemy best/worst analysis on VERDICT BAND (not pp).
    per_enemy: Dict[str, Any] = {}
    best_cells: set[Tuple[str, str]] = set()
    for enemy_label in ENEMIES:
        subset = [r for r in rows if r["enemy"] == enemy_label]
        # Best = lowest verdict_rank (WIN_CHEAP < WIN_COSTLY < LOSS_ROUT).
        best = min(subset, key=lambda r: (r["verdict_rank"], r["atk_loss_pct"]))
        worst = max(subset, key=lambda r: (r["verdict_rank"], r["atk_loss_pct"]))
        # Best COMPOSITION (across any tactic) — for the "worst comp is punished" check.
        by_comp: Dict[str, List[int]] = {}
        for r in subset:
            by_comp.setdefault(r["composition"], []).append(r["verdict_rank"])
        # A comp's "canonical rank" for this enemy = its BEST tactic under that comp.
        comp_ranks = {c: min(r) for c, r in by_comp.items()}
        best_comp = min(comp_ranks.items(), key=lambda kv: kv[1])
        worst_comp = max(comp_ranks.items(), key=lambda kv: kv[1])
        per_enemy[enemy_label] = {
            "best_cell": {"composition": best["composition"], "tactic": best["tactic"],
                          "atk_loss_pct": best["atk_loss_pct"], "verdict": best["verdict"]},
            "worst_cell": {"composition": worst["composition"], "tactic": worst["tactic"],
                           "atk_loss_pct": worst["atk_loss_pct"], "verdict": worst["verdict"]},
            "best_comp": {"composition": best_comp[0], "verdict_rank": best_comp[1]},
            "worst_comp": {"composition": worst_comp[0], "verdict_rank": worst_comp[1]},
            "comp_rank_delta": int(worst_comp[1] - best_comp[1]),
            "spread_pct": int(worst["atk_loss_pct"] - best["atk_loss_pct"]),
        }
        best_cells.add((best["composition"], best["tactic"]))

    return {
        "schema": "phase2_decision_certification_v1",
        "enemies": {k: {"troops": dict(v["troops"]), "gear": dict(v.get("gear") or {})}
                    for k, v in sorted(ENEMIES.items())},
        "rows": rows,
        "per_enemy": per_enemy,
        "dominant_strategy": len(best_cells) == 1,
        "distinct_best_cells": sorted(best_cells),
        "content_note": (
            "Tiered unit blueprints (spear_t1, skirmisher_t1, light_cav_t1) have "
            "raw-stat inflation in base_stats_milli — spear defense is 2.8x militia's. "
            "Counter matrix +15% is small vs those stat gaps, so RPS shape is muddied "
            "by raw dominance. Follow-up phase: retune tiered stats to lean into tag "
            "roles (spear tanky/low-dmg, cav high-atk/low-def, skirmisher mobile/fragile)."
        ),
    }


def _print(report: Dict[str, Any]) -> None:
    print(f"# Phase 2 DECISION certification v2 (schema={report['schema']})")
    print(f"Dominant strategy? {report['dominant_strategy']}   Distinct best cells: {report['distinct_best_cells']}")
    print(f"Content note: {report['content_note'][:100]}...")
    print()
    print("## Per-enemy summary")
    for e, s in report["per_enemy"].items():
        print(f"  {e}:")
        print(f"    best_cell  = {s['best_cell']}")
        print(f"    worst_cell = {s['worst_cell']}")
        print(f"    best_comp={s['best_comp']['composition']} rank={s['best_comp']['verdict_rank']} "
              f"| worst_comp={s['worst_comp']['composition']} rank={s['worst_comp']['verdict_rank']} "
              f"| rank_delta={s['comp_rank_delta']} | pp_delta={s['spread_pct']}")
    print()
    print("| enemy           | composition    | tactic          | loss% | verdict       |")
    for r in report["rows"]:
        print(f"| {r['enemy']:16s}| {r['composition']:15s}| {r['tactic']:16s}| "
              f"{r['atk_loss_pct']:5d} | {r['verdict']:14s}|")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    report = certify()
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    _print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
