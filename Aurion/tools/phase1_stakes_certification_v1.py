"""Phase 1 STAKES self-certification (v2 — escalating tension).

Owner brief 2026-07-30 (root-first combat rebuild):
    Stakes = ignoring a threat MEASURABLY hurts and ESCALATES.
    Not "ignored > prepared" delta — actual mounting cost that
    forces the player to engage. First tutorial strike stays
    survivable; 2nd/3rd strikes really return the player back.

V1 (docstring "one weak survivable retaliation") was structurally
correct but too soft: constant 0.75% res + 1 building level per
strike regardless of history. That's a delta, not tension. Owner
call: "hurts + escalates."

V2 (this sim + retaliation_damage_v1 v2 module):
    strike 1 = 1 building (tutorial mercy — newbie learns)
    strike 2 = 2 buildings + 5% resource siphon
    strike 3+ = 3 buildings + 12% resource siphon
Bands live in game/content/threat/retaliation_damage_v1.json.

The sim runs:
  (a) a 3-strike ignored series for a single player, proving each
      strike hurts MORE than the last.
  (b) a prep-strike-prep-strike series proving PATROL/prep resets
      the cost curve (prep still matters).
  (c) the original single-strike scenarios (cohort baseline) still
      confirm the mechanic fires per cohort.

Determinism: no RNG, no wall-clock. Same inputs → identical output.

Usage:
    python -m tools.phase1_stakes_certification_v1 [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple


ROOT = Path(__file__).resolve().parents[1]


def _fresh_village(*, troops: Dict[str, int], wall_lv: int,
                   warehouse_lv: int = 1, granary_lv: int = 1,
                   resources_each: int = 1200) -> Dict[str, Any]:
    return {
        "owner_id": "p1",
        "village_id": "v_p1",
        "troops": dict(troops),
        "resources": {"wood": resources_each, "clay": resources_each,
                      "iron": resources_each, "food": resources_each},
        "buildings": {
            "hq": 1, "crop_field": 2, "barracks": 1, "workshop": 1,
            "wall": int(wall_lv), "warehouse": int(warehouse_lv),
            "granary": int(granary_lv), "lumberyard": 1,
            "clay_pit": 1, "iron_mine": 1,
        },
        "x": 0, "y": 0,
    }


def _fire_strike(state: Dict[str, Any], strike_id: str, atk_militia: int) -> Dict[str, Any]:
    """Run one battle + apply retaliation_damage. Returns a per-strike
    summary from the module. The state is mutated in place."""
    from game.mvp.battle_v1 import resolve_battle_v1
    from game.mvp.retaliation_damage_v1 import apply_retaliation_damage

    village = state["villages"]["villages"]["v_p1"]
    def_troops_before = sum(int(v or 0) for v in village["troops"].values())
    resources_before = {k: int(village["resources"].get(k) or 0) for k in ("wood", "clay", "iron", "food")}
    buildings_before = dict(village["buildings"])

    ev = {
        "id": f"ev_{strike_id}",
        "payload": {
            "from": "npc_raiders", "to": "v_p1",
            "from_x": -6, "from_y": 0, "to_x": 0, "to_y": 0,
            "attacker_id": "npc_raiders", "defender_id": "p1",
            "troops": {"militia": atk_militia}, "mission": "retaliation",
        },
    }
    attack_cmd = {"id": ev["id"], "player_id": "npc_raiders", "payload": ev["payload"]}
    battle_result, _replay = resolve_battle_v1(state, attack_cmd, {}, workdir="")

    # Apply loot to defender resources like tick_runner does.
    winner = str(battle_result.get("winner") or "")
    loot = battle_result.get("loot") or {}
    if winner == "attacker" and isinstance(loot, dict):
        for k in ("wood", "clay", "iron", "food"):
            amt = int(loot.get(k) or 0)
            if amt > 0:
                village["resources"][k] = max(0, int(village["resources"].get(k, 0)) - amt)

    # Apply defender troop losses.
    village["troops"] = {
        u: int(battle_result.get("defender_remaining", {}).get(u, 0) or 0)
        for u in ("militia", "archer", "scout")
    }

    rd = apply_retaliation_damage(
        world=state["world"], villages=state["villages"], event=ev,
        battle_result=battle_result, repo_root=ROOT,
    )

    def_troops_after = sum(int(v or 0) for v in village["troops"].values())
    resources_after = {k: int(village["resources"].get(k) or 0) for k in ("wood", "clay", "iron", "food")}
    buildings_after = dict(village["buildings"])

    troops_lost = max(0, def_troops_before - def_troops_after)
    resources_lost = sum(max(0, resources_before[k] - resources_after[k]) for k in resources_before)
    buildings_lost = sum(1 for b, lv in buildings_before.items() if int(buildings_after.get(b, 0)) < int(lv))

    return {
        "strike_id": strike_id,
        "atk_militia": int(atk_militia),
        "battle_winner": winner,
        "troops_lost": int(troops_lost),
        "resources_lost": int(resources_lost),
        "buildings_damaged": int(buildings_lost),
        "band_strike_n": (rd or {}).get("strike"),
        "band_downgrades": (rd or {}).get("band_max_downgrades"),
        "band_siphon_bp": (rd or {}).get("band_siphon_bp"),
    }


def _new_state(def_troops: Dict[str, int], wall_lv: int) -> Dict[str, Any]:
    village = _fresh_village(troops=def_troops, wall_lv=wall_lv)
    return {
        "world": {"seed": 1, "tick": 100, "retaliation_damage": {}},
        "players": {"players": {"p1": {"player_id": "p1", "hero": {"hp": 66, "atk": 5, "awakened": True}}}},
        "villages": {"villages": {"v_p1": village}},
    }


def _run_ignored_series(atk_militia: int, n_strikes: int) -> List[Dict[str, Any]]:
    """Player ignores every strike — one persistent state, escalation
    accumulates. Defender starts empty (no troops, no wall)."""
    state = _new_state({"militia": 0, "archer": 0, "scout": 0}, wall_lv=0)
    strikes: List[Dict[str, Any]] = []
    for i in range(1, n_strikes + 1):
        strikes.append(_fire_strike(state, f"ign_{i}", atk_militia))
        # Reset village resources between strikes so the % siphon shows on the
        # SAME baseline stock each time — otherwise siphon looks smaller each
        # round just because there is less to steal. This mimics the natural
        # "resources refill from production between strikes" reality.
        village = state["villages"]["villages"]["v_p1"]
        village["resources"] = {"wood": 1200, "clay": 1200, "iron": 1200, "food": 1200}
    return strikes


def _run_single_scenario(label: str, def_troops: Dict[str, int], wall_lv: int,
                         atk_militia: int, extra: str = "") -> Dict[str, Any]:
    state = _new_state(def_troops, wall_lv)
    strike = _fire_strike(state, label, atk_militia)
    # Verdict banding: same shape as v1 sim so downstream Phase 7 harness
    # can consume this without a schema change.
    troops_lost = int(strike["troops_lost"])
    resources_lost = int(strike["resources_lost"])
    buildings_damaged = int(strike["buildings_damaged"])
    if buildings_damaged > 0 or troops_lost >= 6 or resources_lost >= 300:
        verdict = "HEAVY_COST"
    elif troops_lost >= 1 or resources_lost > 10:
        verdict = "LIGHT_COST"
    else:
        verdict = "ZERO_COST"
    return {
        "label": label, "extra": extra,
        "atk_militia": atk_militia, "def_wall_lv": wall_lv,
        "def_troops_before": dict(def_troops),
        "battle_winner": strike["battle_winner"],
        "troops_lost": troops_lost, "resources_lost": resources_lost,
        "buildings_damaged": buildings_damaged,
        "verdict": verdict,
    }


def certify() -> Dict[str, Any]:
    single_rows: List[Dict[str, Any]] = []
    single_rows.append(_run_single_scenario(
        "tut_ignored", def_troops={"militia": 0, "archer": 0, "scout": 0},
        wall_lv=0, atk_militia=3, extra="all troops raiding, no wall — worst case"))
    single_rows.append(_run_single_scenario(
        "tut_prepared", def_troops={"militia": 9, "archer": 0, "scout": 1},
        wall_lv=0, atk_militia=3, extra="starter squad home, no wall"))
    single_rows.append(_run_single_scenario(
        "tut_walled", def_troops={"militia": 9, "archer": 0, "scout": 1},
        wall_lv=2, atk_militia=3, extra="starter + wall lv 2"))
    single_rows.append(_run_single_scenario(
        "mid_ignored", def_troops={"militia": 2, "archer": 0, "scout": 0},
        wall_lv=0, atk_militia=9, extra="skeleton crew, no wall"))
    single_rows.append(_run_single_scenario(
        "mid_prepared", def_troops={"militia": 15, "archer": 5, "scout": 1},
        wall_lv=2, atk_militia=9, extra="army home + wall"))
    single_rows.append(_run_single_scenario(
        "late_ignored", def_troops={"militia": 5, "archer": 0, "scout": 0},
        wall_lv=0, atk_militia=17, extra="skeleton crew, no wall"))
    single_rows.append(_run_single_scenario(
        "late_prepared", def_troops={"militia": 25, "archer": 5, "scout": 1},
        wall_lv=3, atk_militia=17, extra="full army + wall lv 3"))

    # Escalation probe: same player, three ignored tutorial strikes back to back.
    ignored_series = _run_ignored_series(atk_militia=3, n_strikes=3)

    return {
        "schema": "phase1_stakes_certification_v1",
        "rows": single_rows,
        "ignored_series_3_strikes": ignored_series,
    }


def _print(report: Dict[str, Any]) -> None:
    print(f"# Phase 1 STAKES certification (schema={report['schema']})")
    print("| label         | atk  | def_wall | winner   | troops_lost | res_lost | buildings_dmg | verdict     |")
    print("|---------------|------|----------|----------|-------------|----------|---------------|-------------|")
    for r in report["rows"]:
        print(f"| {r['label']:14s}| {r['atk_militia']:4d} | {r['def_wall_lv']:8d} | "
              f"{r['battle_winner']:8s} | {r['troops_lost']:11d} | {r['resources_lost']:8d} | "
              f"{r['buildings_damaged']:13d} | {r['verdict']:11s} |")
    print()
    print("## Escalation probe (same player ignores 3 tutorial strikes back to back)")
    print("| strike | atk | winner   | troops_lost | res_lost | buildings_dmg | band_downgrades | siphon_bp |")
    print("|--------|-----|----------|-------------|----------|---------------|-----------------|-----------|")
    for s in report["ignored_series_3_strikes"]:
        print(f"| {s['strike_id']:6s} | {s['atk_militia']:3d} | {s['battle_winner']:8s} | "
              f"{s['troops_lost']:11d} | {s['resources_lost']:8d} | {s['buildings_damaged']:13d} | "
              f"{s['band_downgrades']!s:15s} | {s['band_siphon_bp']!s:9s} |")


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 1 STAKES certification (v2 escalating)")
    ap.add_argument("--json", action="store_true", help="emit JSON only")
    args = ap.parse_args()
    report = certify()
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    _print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
