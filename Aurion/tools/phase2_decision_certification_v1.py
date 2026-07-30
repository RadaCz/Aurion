"""Phase 2 COMBAT = DECISION self-certification.

Owner brief 2026-07-30: before every fight the player sees the
enemy composition and CHOOSES composition + tactic + hero action +
gear. Wrong choice = bleed/loss; right choice = cheap win. This
proves the choice measurably steers the outcome — no auto-win
independent of what you pick.

Sim methodology (D5-style, deterministic):
- Fix a canonical enemy (T1 room-1 ruins composition: 6 militia +
  2 archer). Represents the tutorial first fight after which the
  loop unlocks.
- Vary the attacker composition (all-militia vs mixed vs archer-heavy)
  and the attacker tactic across the 6 attack-tagged tactics.
- For each cell, run the real battle_v1 resolver and record
  outcome (winner + defender losses + attacker losses).
- Verdict banding:
    WIN_CHEAP = attacker wins, loses ≤ 20% troops
    WIN_COSTLY = attacker wins, loses 21-60% troops
    LOSS_HEAVY = attacker loses, still bleeds ≥ 20% of squad
    LOSS_ROUT  = attacker loses, near-total wipe

Invariants proven downstream by test_phase_2_decision_v1:
  1. Choice matters: outcomes span a real spread across the matrix
     — not every cell is the same verdict.
  2. Best cell is not universal: no single (comp, tactic) pair
     dominates every enemy scenario. (Anchor invariant against
     rock-paper-scissors collapse.)
  3. Worst cell is meaningfully worse than best cell.
  4. Report shape stable.

Determinism: no RNG, no wall-clock. Same inputs → identical bytes.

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

# Player composition presets. Squad size held equal at 24 so tactic/
# composition variance shows through the int-quantized battle math
# without headcount confounds. 24 units also matches a mid-game
# player state (past tutorial trainups).
COMPOSITIONS: Dict[str, Dict[str, int]] = {
    "all_militia":   {"militia": 24, "archer": 0,  "scout": 0},
    "melee_heavy":   {"militia": 18, "archer": 6,  "scout": 0},
    "balanced":      {"militia": 12, "archer": 12, "scout": 0},
    "archer_heavy":  {"militia": 6,  "archer": 18, "scout": 0},
}

# Three enemy archetypes force a per-enemy CHOICE — the whole
# point of Phase 2. Player scouts, reads comp, picks the right
# composition + tactic. Best cell shifts per enemy → no dominant
# strategy across all enemies (owner brief: "žádný dominantní
# unit/strategie"). The three shapes span the axis:
#   INFANTRY_WALL  = all militia. Tanky and low-damage — favors
#                    a player who brings ranged for range/dmg.
#   RANGED_KEEP    = mostly archer. High damage, low HP — favors
#                    a player who brings melee for HP soak.
#   MIXED_STANDARD = balanced comp. Rewards balanced players.
ENEMIES: Dict[str, Dict[str, int]] = {
    "INFANTRY_WALL":  {"militia": 24, "archer": 0},
    "RANGED_KEEP":    {"militia": 4,  "archer": 20},
    "MIXED_STANDARD": {"militia": 18, "archer": 6},
}


def _run_cell(enemy_label: str, enemy_comp: Dict[str, int],
              comp_label: str, comp: Dict[str, int], tactic: str) -> Dict[str, Any]:
    from game.mvp.battle_v1 import resolve_battle_v1

    state = {
        "world": {"seed": 1, "tick": 100},
        "players": {"players": {"p1": {"player_id": "p1"}}},
        "villages": {"villages": {
            "v_atk": {"owner_id": "p1", "village_id": "v_atk",
                      "troops": dict(comp),
                      "resources": {"wood": 500, "clay": 500, "iron": 500, "food": 500},
                      "buildings": {"hq": 1, "barracks": 1},
                      "x": 0, "y": 0},
            "v_def": {"owner_id": "npc_ruins", "village_id": "v_def",
                      "troops": dict(enemy_comp),
                      "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100},
                      "buildings": {"hq": 1, "wall": 0},
                      "x": 5, "y": 0},
        }},
    }
    attack_cmd = {
        "id": f"ev_p2_{enemy_label}_{comp_label}_{tactic}",
        "player_id": "p1",
        "payload": {
            "from": "v_atk", "to": "v_def",
            "from_x": 0, "from_y": 0, "to_x": 5, "to_y": 0,
            "attacker_id": "p1", "defender_id": "npc_ruins",
            "troops": dict(comp),
            "attacker_tactic": tactic,
            "defender_tactic": "FORTIFY_DELAY",
            "mission": "raid",
        },
    }
    result, _replay = resolve_battle_v1(state, attack_cmd, {}, workdir="")

    winner = str(result.get("winner") or "")
    atk_losses = result.get("attacker_losses") or {}
    atk_start = sum(int(v or 0) for v in comp.values())
    atk_lost = sum(int(v or 0) for v in atk_losses.values())
    atk_loss_pct = 0 if atk_start == 0 else int(round(100 * atk_lost / atk_start))

    if winner == "attacker":
        if atk_loss_pct <= 20:
            verdict = "WIN_CHEAP"
        elif atk_loss_pct <= 60:
            verdict = "WIN_COSTLY"
        else:
            verdict = "WIN_PYRRHIC"
    else:
        if atk_loss_pct >= 90:
            verdict = "LOSS_ROUT"
        elif atk_loss_pct >= 20:
            verdict = "LOSS_HEAVY"
        else:
            verdict = "LOSS_LIGHT"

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
    }


def _best_worst_for(rows, key: str):
    subset = [r for r in rows if r["enemy"] == key]
    best = min(subset, key=lambda r: r["atk_loss_pct"])
    worst = max(subset, key=lambda r: r["atk_loss_pct"])
    return best, worst


def certify() -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    for enemy_label, enemy_comp in sorted(ENEMIES.items()):
        for comp_label, comp in sorted(COMPOSITIONS.items()):
            for tactic in ATTACKER_TACTICS:
                rows.append(_run_cell(enemy_label, enemy_comp, comp_label, comp, tactic))

    per_enemy_summary: Dict[str, Any] = {}
    for enemy_label in ENEMIES:
        best, worst = _best_worst_for(rows, enemy_label)
        per_enemy_summary[enemy_label] = {
            "best": {"composition": best["composition"], "tactic": best["tactic"],
                     "atk_loss_pct": best["atk_loss_pct"], "verdict": best["verdict"]},
            "worst": {"composition": worst["composition"], "tactic": worst["tactic"],
                      "atk_loss_pct": worst["atk_loss_pct"], "verdict": worst["verdict"]},
            "spread_pct": int(worst["atk_loss_pct"] - best["atk_loss_pct"]),
        }

    # RPS invariant: no single (comp, tactic) pair is best across ALL enemies.
    # If the SAME cell wins every enemy, the "decision" is a wash.
    best_cells = set()
    for enemy_label in ENEMIES:
        b = per_enemy_summary[enemy_label]["best"]
        best_cells.add((b["composition"], b["tactic"]))
    dominant_strategy = len(best_cells) == 1

    return {
        "schema": "phase2_decision_certification_v1",
        "enemies": {k: dict(v) for k, v in sorted(ENEMIES.items())},
        "rows": rows,
        "per_enemy": per_enemy_summary,
        "dominant_strategy": bool(dominant_strategy),
        "distinct_best_cells": sorted(best_cells),
    }


def _print_table(report: Dict[str, Any]) -> None:
    print(f"# Phase 2 DECISION certification (schema={report['schema']})")
    print(f"Enemies: {report['enemies']}")
    print(f"Dominant strategy across all enemies? {report['dominant_strategy']}")
    print(f"Distinct best cells across enemies: {report['distinct_best_cells']}")
    print()
    print("## Per-enemy best/worst")
    for enemy, summ in report["per_enemy"].items():
        print(f"  {enemy}:")
        print(f"    best  = {summ['best']}")
        print(f"    worst = {summ['worst']}")
        print(f"    spread = {summ['spread_pct']}%")
    print()
    print("| enemy           | composition    | tactic          | atk_lost | loss% | winner   | verdict       |")
    print("|-----------------|----------------|-----------------|----------|-------|----------|---------------|")
    for r in report["rows"]:
        print(f"| {r['enemy']:16s}| {r['composition']:15s}| {r['tactic']:16s}| "
              f"{r['atk_lost_total']:8d} | {r['atk_loss_pct']:5d} | {r['winner']:8s} | "
              f"{r['verdict']:14s}|")


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 2 DECISION certification (deterministic)")
    ap.add_argument("--json", action="store_true", help="emit JSON only")
    args = ap.parse_args()

    report = certify()
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    _print_table(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
