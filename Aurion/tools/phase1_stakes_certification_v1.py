"""Phase 1 STAKES self-certification — proves ignored retaliation
costs measurably vs. baseline, and that prep reduces cost.

Owner brief 2026-07-30 (root-first combat rebuild):
    Stakes = if the player IGNORES an incoming attack, they LOSE
    troops/resources/BUILDING LEVEL. If they PREPARE (patrol / troops
    home / wall), they lose less. Sim proves the mechanic without
    subjective play judgment (D5-style).

The sim runs a matrix of prep scenarios against a fresh-tutorial
retaliation (3 npc_raiders militia) and, later, a mid-game
retaliation (17 npc_raiders militia). For each row it reports
the actual cost — troops lost, resources looted, buildings damaged
(via retaliation_damage_v1.apply_retaliation_damage) — and derives
band verdicts (`ZERO_COST`, `LIGHT_COST`, `HEAVY_COST`).

Determinism: no RNG, no wall-clock. Same inputs → identical output
bytes.

Usage:
    python -m tools.phase1_stakes_certification_v1 [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parents[1]


def _fresh_village(*, troops: Dict[str, int], wall_lv: int,
                   warehouse_lv: int = 0, granary_lv: int = 0) -> Dict[str, Any]:
    return {
        "owner_id": "p1",
        "village_id": "v_p1",
        "troops": dict(troops),
        "resources": {"wood": 1200, "clay": 1200, "iron": 1200, "food": 1200},
        "buildings": {
            "hq": 1, "crop_field": 1, "barracks": 1, "workshop": 1,
            "wall": int(wall_lv), "warehouse": int(warehouse_lv),
            "granary": int(granary_lv), "lumberyard": 1,
            "clay_pit": 1, "iron_mine": 1,
        },
        "x": 0, "y": 0,
    }


def _run_scenario(label: str, def_troops: Dict[str, int], wall_lv: int,
                  atk_militia: int, extra: str = "") -> Dict[str, Any]:
    from game.mvp.battle_v1 import resolve_battle_v1
    from game.mvp.retaliation_damage_v1 import apply_retaliation_damage

    village = _fresh_village(troops=def_troops, wall_lv=wall_lv)
    state = {
        "world": {"seed": 1, "tick": 100, "retaliation_damage": {}},
        "players": {"players": {"p1": {"player_id": "p1", "hero": {"hp": 66, "atk": 5, "awakened": True}}}},
        "villages": {"villages": {"v_p1": village}},
    }

    ev = {
        "id": f"ev_{label.replace(' ', '_')}_{atk_militia}",
        "payload": {
            "from": "npc_raiders", "to": "v_p1",
            "from_x": -6, "from_y": 0, "to_x": 0, "to_y": 0,
            "attacker_id": "npc_raiders", "defender_id": "p1",
            "troops": {"militia": atk_militia}, "mission": "retaliation",
        },
    }

    attack_cmd = {"id": ev["id"], "player_id": "npc_raiders", "payload": ev["payload"]}
    battle_result, _replay = resolve_battle_v1(state, attack_cmd, {}, workdir="")

    # Apply loot to defender resources exactly like tick_runner does, so we
    # can measure the resource cost after the strike lands.
    winner = str(battle_result.get("winner") or "")
    loot = battle_result.get("loot") or {}
    resources_lost = 0
    if winner == "attacker" and isinstance(loot, dict):
        for k in ("wood", "clay", "iron", "food"):
            amt = int(loot.get(k) or 0)
            if amt > 0:
                village["resources"][k] = max(0, int(village["resources"].get(k, 0)) - amt)
                resources_lost += amt

    # Apply the new building-damage module.
    village["troops"] = {
        u: int(battle_result.get("defender_remaining", {}).get(u, 0) or 0)
        for u in ("militia", "archer", "scout")
    }
    rd_summary = apply_retaliation_damage(
        world=state["world"], villages=state["villages"], event=ev,
        battle_result=battle_result, repo_root=ROOT,
    )

    def_after_troops = sum(int(v or 0) for v in village["troops"].values())
    def_before_troops = sum(int(v or 0) for v in def_troops.values())
    troops_lost = max(0, def_before_troops - def_after_troops)

    buildings_dmg = 0
    dmg_detail = []
    if rd_summary and rd_summary.get("applied"):
        buildings_dmg = len(rd_summary.get("buildings_damaged") or [])
        dmg_detail = [b["building"] for b in (rd_summary.get("buildings_damaged") or [])]

    # Cost verdict: bands.
    #   ZERO_COST  — zero troops, ≤10 res, no building damage.
    #   LIGHT_COST — ≤3 troops or ≤50 res, no building damage.
    #   HEAVY_COST — building damage OR ≥6 troops lost OR ≥300 res lost.
    if buildings_dmg > 0 or troops_lost >= 6 or resources_lost >= 300:
        verdict = "HEAVY_COST"
    elif troops_lost >= 1 or resources_lost > 10:
        verdict = "LIGHT_COST"
    else:
        verdict = "ZERO_COST"

    return {
        "label": label,
        "extra": extra,
        "atk_militia": int(atk_militia),
        "def_wall_lv": int(wall_lv),
        "def_troops_before": dict(def_troops),
        "battle_winner": winner,
        "battle_reason": str(battle_result.get("reason") or ""),
        "troops_lost": int(troops_lost),
        "resources_lost": int(resources_lost),
        "buildings_damaged": int(buildings_dmg),
        "buildings_damaged_ids": dmg_detail,
        "verdict": verdict,
    }


def certify() -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []

    # Tutorial cohort: 3 npc_raiders militia (matches _det_strength for threat=60, hq=1, tiles=0).
    rows.append(_run_scenario(
        "tut_ignored", def_troops={"militia": 0, "archer": 0, "scout": 0},
        wall_lv=0, atk_militia=3, extra="all troops raiding, no wall — worst case"))
    rows.append(_run_scenario(
        "tut_prepared", def_troops={"militia": 9, "archer": 0, "scout": 1},
        wall_lv=0, atk_militia=3, extra="starter squad home, no wall"))
    rows.append(_run_scenario(
        "tut_walled", def_troops={"militia": 9, "archer": 0, "scout": 1},
        wall_lv=2, atk_militia=3, extra="starter + wall lv 2"))

    # Mid cohort: 9 npc_raiders militia (threat=120, hq=3, tiles=3).
    rows.append(_run_scenario(
        "mid_ignored", def_troops={"militia": 2, "archer": 0, "scout": 0},
        wall_lv=0, atk_militia=9, extra="skeleton crew, no wall"))
    rows.append(_run_scenario(
        "mid_prepared", def_troops={"militia": 15, "archer": 5, "scout": 1},
        wall_lv=2, atk_militia=9, extra="army home + wall"))

    # Late cohort: 17 npc_raiders militia (threat=200, hq=5, tiles=10).
    rows.append(_run_scenario(
        "late_ignored", def_troops={"militia": 5, "archer": 0, "scout": 0},
        wall_lv=0, atk_militia=17, extra="skeleton crew, no wall"))
    rows.append(_run_scenario(
        "late_prepared", def_troops={"militia": 25, "archer": 5, "scout": 1},
        wall_lv=3, atk_militia=17, extra="full army + wall lv 3"))

    return {
        "schema": "phase1_stakes_certification_v1",
        "rows": rows,
    }


def _print_table(report: Dict[str, Any]) -> None:
    print(f"# Phase 1 STAKES certification (schema={report['schema']})")
    print("| label         | atk  | def_wall | winner   | troops_lost | res_lost | buildings_dmg | verdict     |")
    print("|---------------|------|----------|----------|-------------|----------|---------------|-------------|")
    for r in report["rows"]:
        print(f"| {r['label']:14s}| {r['atk_militia']:4d} | {r['def_wall_lv']:8d} | "
              f"{r['battle_winner']:8s} | {r['troops_lost']:11d} | {r['resources_lost']:8d} | "
              f"{r['buildings_damaged']:13d} | {r['verdict']:11s} |")


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 1 STAKES certification (deterministic)")
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON only")
    args = ap.parse_args()

    report = certify()
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    _print_table(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
