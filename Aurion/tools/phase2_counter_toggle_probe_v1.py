"""Phase 2 counter-toggle disconfirming probe — the falsifiable test.

Owner strengthen 2026-07-30 (Phase 2 v2 false-pass call-out):
    "Neměř swing (ten může být z čehokoli), měř, že countery jsou
    PŘÍČINOU. Vypni counter matici (vynuluj bonusy) a dokaž, že se
    výsledek ZMĚNÍ. Když counter-on == counter-off, rozhoduje hrubá
    síla, ne RPS = fail."

This module runs the same matrix TWICE — once with the live
counters_v1.json config, once with all bonus_bp forced to 0 —
and reports the per-cell delta. If most cells show delta == 0,
raw stats dominate and any "RPS" report is measuring stat power,
not counter tags.

Sole diagnostic tool. Read the matrix, see whether counters
actually drive combat. Determinism: no RNG, no wall-clock.

Usage:
    python -m tools.phase2_counter_toggle_probe_v1 [--json]
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, Tuple


ROOT = Path(__file__).resolve().parents[1]
COUNTERS_PATH = ROOT / "game" / "content" / "units" / "counters_v1.json"


COMPS: Dict[str, Tuple[Dict[str, int], Dict[str, int]]] = {
    "militia_only":    ({"militia": 24}, {}),
    "archer_heavy":    ({"militia": 0, "archer": 24}, {}),
    "spear_gear":      ({"militia": 0}, {"unitgear/spear_t1": 24}),
    "skirmisher_gear": ({"militia": 0}, {"unitgear/skirmisher_t1": 24}),
}
ENEMIES: Dict[str, Tuple[Dict[str, int], Dict[str, int]]] = {
    "INFANTRY": ({"militia": 24}, {}),
    "RANGED":   ({"militia": 4, "archer": 20}, {}),
    "CAVALRY":  ({}, {"unitgear/light_cav_t1": 24}),
}


def _run_cell(atk_troops: Dict[str, int], atk_gear: Dict[str, int],
              def_troops: Dict[str, int], def_gear: Dict[str, int]) -> Dict[str, Any]:
    # Reload battle_v1 so it re-reads counters config on each call.
    import game.mvp.battle_v1
    importlib.reload(game.mvp.battle_v1)
    from game.mvp.battle_v1 import resolve_battle_v1

    state = {
        "world": {"seed": 1, "tick": 100},
        "players": {"players": {"p1": {"player_id": "p1"}}},
        "villages": {"villages": {
            "v_atk": {"owner_id": "p1", "village_id": "v_atk",
                      "troops": dict(atk_troops), "militia_gear": dict(atk_gear),
                      "resources": {"wood": 500, "clay": 500, "iron": 500, "food": 500},
                      "buildings": {"hq": 1, "barracks": 1}, "x": 0, "y": 0},
            "v_def": {"owner_id": "npc", "village_id": "v_def",
                      "troops": dict(def_troops), "militia_gear": dict(def_gear),
                      "resources": {"wood": 500, "clay": 500, "iron": 500, "food": 500},
                      "buildings": {"hq": 1, "wall": 0}, "x": 5, "y": 0},
        }},
    }
    cmd = {"id": "ev", "player_id": "p1",
           "payload": {"from": "v_atk", "to": "v_def",
                       "from_x": 0, "from_y": 0, "to_x": 5, "to_y": 0,
                       "attacker_id": "p1", "defender_id": "npc",
                       "troops": dict(atk_troops),
                       "attacker_tactic": "STEADY_ADVANCE",
                       "defender_tactic": "FORTIFY_DELAY",
                       "mission": "raid"}}
    result, _replay = resolve_battle_v1(state, cmd, {}, workdir="")
    atk_start = sum(atk_troops.values()) + sum(atk_gear.values())
    atk_lost = sum((result.get("attacker_losses") or {}).values())
    return {
        "winner": str(result.get("winner") or ""),
        "loss_pct": int(round(100 * atk_lost / max(1, atk_start))),
    }


def _run_matrix() -> Dict[Tuple[str, str], Dict[str, Any]]:
    matrix: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for cname, (ct, cg) in COMPS.items():
        for ename, (et, eg) in ENEMIES.items():
            matrix[(cname, ename)] = _run_cell(ct, cg, et, eg)
    return matrix


def certify() -> Dict[str, Any]:
    orig = COUNTERS_PATH.read_text(encoding="utf-8")
    try:
        # Counters ON
        on_matrix = _run_matrix()

        # Counters OFF — zero all bonus_bp
        cfg_off = json.loads(orig)
        for rule in cfg_off.get("rules", []):
            if isinstance(rule, dict):
                rule["bonus_bp"] = 0
        COUNTERS_PATH.write_text(json.dumps(cfg_off), encoding="utf-8")
        off_matrix = _run_matrix()
    finally:
        # Always restore original counters config.
        COUNTERS_PATH.write_text(orig, encoding="utf-8")
        # Reload one more time so caller sees ON state.
        import game.mvp.battle_v1
        importlib.reload(game.mvp.battle_v1)

    cells = []
    total_delta = 0
    n_moved_cells = 0
    for key in sorted(on_matrix.keys()):
        on = on_matrix[key]
        off = off_matrix[key]
        delta = int(on["loss_pct"]) - int(off["loss_pct"])
        winner_changed = on["winner"] != off["winner"]
        if delta != 0 or winner_changed:
            n_moved_cells += 1
        total_delta += abs(delta)
        cells.append({
            "composition": key[0],
            "enemy": key[1],
            "loss_pct_on": int(on["loss_pct"]),
            "loss_pct_off": int(off["loss_pct"]),
            "delta_pct": int(delta),
            "winner_on": on["winner"],
            "winner_off": off["winner"],
            "winner_changed": bool(winner_changed),
        })

    return {
        "schema": "phase2_counter_toggle_probe_v1",
        "cells": cells,
        "total_cells": len(cells),
        "cells_moved_by_counters": n_moved_cells,
        "total_abs_delta_pct": total_delta,
    }


def _print(report: Dict[str, Any]) -> None:
    print(f"# Phase 2 counter-toggle probe (schema={report['schema']})")
    print(f"cells where counters changed outcome: {report['cells_moved_by_counters']}/{report['total_cells']}")
    print(f"total absolute delta across matrix: {report['total_abs_delta_pct']}pp")
    print()
    print(f"{'composition':17s} {'enemy':10s} {'on%':5s} {'off%':5s} {'delta':6s} {'winner_flip':11s}")
    print("-" * 70)
    for c in report["cells"]:
        flip = "YES" if c["winner_changed"] else ""
        print(f"{c['composition']:17s} {c['enemy']:10s} "
              f"{c['loss_pct_on']:5d} {c['loss_pct_off']:5d} {c['delta_pct']:+6d} {flip:11s}")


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
