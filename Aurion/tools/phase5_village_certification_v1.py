"""Phase 5 VILLAGE self-certification — proves the wall (and by
extension, building priority) measurably shapes battle outcomes.

Owner brief 2026-07-30 (root-first combat rebuild, Phase 5): budovy
řídí bojová rozhodnutí, ne jen produkci. Wall/scout_hut/workshop/
forge/research_lab dávají obranné a taktické možnosti co rozhodují
o přežití Fáze-1 hrozby a výhře Fáze-2 bojů.

Root diagnosis: pre-Phase-5, _WALL_DEF_PER_LEVEL was 2 — the wall
was invisible in Phase 1 sim (walled tut scenario showed same
losses as un-walled). "Build a wall" was a resource sink, not a
tactical decision.

Phase 5 change: _WALL_DEF_PER_LEVEL 2 → 5. Wall lv 3 = +15 def
(equivalent to 15 extra militia defenders). Real investment.

This sim proves: for the same defender troop count, wall level
measurably shifts attacker cost. And the shift respects a curve —
each wall level buys real survivability, not a flat step.

Invariants pinned downstream:
  1. Wall lv 3 measurably reduces attacker's win-cost vs wall lv 0
     (from the same defender perspective, the attacker takes more
     losses to win — the wall did something).
  2. Wall levels stack (lv 5 > lv 3 > lv 0 in defender survivability).
  3. No wall level makes the attacker LOSE the fight in this test —
     the wall is a defensive buff, not a hard gate.
  4. Report shape stable.

Determinism: no RNG, no wall-clock. Same inputs → same bytes.

Usage:
    python -m tools.phase5_village_certification_v1 [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List


def _run(atk_troops: Dict[str, int], def_troops: Dict[str, int], wall_level: int) -> Dict[str, Any]:
    from game.mvp.battle_v1 import resolve_battle_v1

    state = {
        "world": {"seed": 1, "tick": 100},
        "players": {"players": {"p1": {"player_id": "p1"}}},
        "villages": {"villages": {
            "v_atk": {"owner_id": "npc_raiders", "village_id": "v_atk",
                      "troops": dict(atk_troops),
                      "resources": {"wood": 500, "clay": 500, "iron": 500, "food": 500},
                      "buildings": {"hq": 1, "barracks": 1},
                      "x": 0, "y": 0},
            "v_def": {"owner_id": "p1", "village_id": "v_def",
                      "troops": dict(def_troops),
                      "resources": {"wood": 1200, "clay": 1200, "iron": 1200, "food": 1200},
                      "buildings": {"hq": 1, "wall": int(wall_level), "barracks": 1,
                                    "warehouse": 1, "granary": 1, "workshop": 1},
                      "x": 5, "y": 0},
        }},
    }
    cmd = {
        "id": f"ev_p5_wall{wall_level}",
        "player_id": "npc_raiders",
        "payload": {
            "from": "v_atk", "to": "v_def",
            "from_x": 0, "from_y": 0, "to_x": 5, "to_y": 0,
            "attacker_id": "npc_raiders", "defender_id": "p1",
            "troops": dict(atk_troops),
            "attacker_tactic": "AGGRESSIVE_PUSH",
            "defender_tactic": "FORTIFY_DELAY",
            "mission": "raid",
        },
    }
    result, _replay = resolve_battle_v1(state, cmd, {}, workdir="")

    atk_start = sum(int(v or 0) for v in atk_troops.values())
    def_start = sum(int(v or 0) for v in def_troops.values())
    atk_lost = sum(int(v or 0) for v in (result.get("attacker_losses") or {}).values())
    def_lost = sum(int(v or 0) for v in (result.get("defender_losses") or {}).values())
    return {
        "wall_level": int(wall_level),
        "winner": str(result.get("winner") or ""),
        "atk_start": atk_start,
        "atk_lost": atk_lost,
        "atk_loss_pct": int(round(100 * atk_lost / max(1, atk_start))),
        "def_start": def_start,
        "def_lost": def_lost,
        "def_loss_pct": int(round(100 * def_lost / max(1, def_start))),
    }


def certify() -> Dict[str, Any]:
    # A canonical mid-game defense: 12 militia + 4 archer defender,
    # 20 militia attacker (raider force). Vary wall from 0 to 6.
    atk = {"militia": 20, "archer": 0}
    dfn = {"militia": 12, "archer": 4}
    rows: List[Dict[str, Any]] = []
    for wall in (0, 1, 2, 3, 5, 6):
        rows.append(_run(atk, dfn, wall))

    return {
        "schema": "phase5_village_certification_v1",
        "attacker": dict(atk),
        "defender": dict(dfn),
        "rows": rows,
    }


def _print(report: Dict[str, Any]) -> None:
    print(f"# Phase 5 VILLAGE certification (schema={report['schema']})")
    print(f"Attacker: {report['attacker']}   Defender troops: {report['defender']}")
    print()
    print("| wall_lv | winner   | atk_loss% | def_loss% |")
    print("|---------|----------|-----------|-----------|")
    for r in report["rows"]:
        print(f"| {r['wall_level']:7d} | {r['winner']:8s} | {r['atk_loss_pct']:9d} | {r['def_loss_pct']:9d} |")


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
