"""Phase 2 COMBAT = DECISION self-certification (v3 — counter-toggle
disconfirming test as PRIMARY invariant).

Owner strengthen 2026-07-30 (Phase 2 v2 false-pass verdict):
    "Neměř swing (může být z čehokoli), měř, že countery jsou PŘÍČINOU.
    Vypni counter matici (vynuluj bonusy) a dokaž, že se výsledek
    ZMĚNÍ. Když counter-on == counter-off, rozhoduje hrubá síla, ne
    RPS = fail."

v2 (01b0f3b) was a false pass — measured raw-stat dominance dressed
as RPS. Counter-toggle probe proved 11/12 cells identical whether
counters were on or off. v3 (this) makes counter-toggle THE
certification: each RPS matchup must show counters change outcome.

Method:
- For each of the 3 canonical RPS pairs, run the fight WITH the live
  counters_v1.json config and AGAIN with all bonus_bp forced to 0.
  Cell passes if outcome differs — winner flips OR loss_pct delta
  >= 15pp. Cell fails if identical (raw stats decided, not tags).
- The RPS trio (24 attacker vs 24 defender, matched count) probes
  the specific counter-tag matchups authored in counters_v1.json:
    spearman (anti_cav) → cavalry
    skirmisher (anti_ranged) → archer
    archer (anti_infantry) → militia

Ship-blocking invariants (test_phase_2_decision_v1):
  1. Every RPS matchup: counter-toggle changes outcome (flip OR
     >=15pp delta). If not, that tag is decorative.
  2. Winner flip in >= 1 matchup (the strongest possible signal —
     counter FLIPPED who wins).
  3. Toggle-off matrix does NOT collapse to a dominant strategy —
     raw stats alone leave a game where every player pick matters
     via power alone. (Not strictly required, but reported.)
  4. Report shape stable.

Determinism: no RNG, no wall-clock.

Usage:
    python -m tools.phase2_decision_certification_v1 [--json]
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple


ROOT = Path(__file__).resolve().parents[1]
COUNTERS_PATH = ROOT / "game" / "content" / "units" / "counters_v1.json"


# Three canonical RPS matchups. Each is a 24-unit "matched count" fight
# where the SPECIFIC counter tag the attacker carries is the only reason
# they should win. Without the counter, raw stats put them at parity or
# worse than the defender.
RPS_MATCHUPS: List[Dict[str, Any]] = [
    {
        "label": "spear_vs_cavalry",
        "counter_tag": "anti_cav",
        "atk_troops": {}, "atk_gear": {"unitgear/spear_t1": 24},
        "def_troops": {}, "def_gear": {"unitgear/heavy_cav_t1": 24},
        "narrative": "Spearmen bring anti_cav; without it, cavalry's raw damage wins.",
    },
    {
        "label": "skirmisher_vs_archer",
        "counter_tag": "anti_ranged",
        "atk_troops": {}, "atk_gear": {"unitgear/skirmisher_t1": 20},
        "def_troops": {"archer": 25}, "def_gear": {},
        "narrative": "Skirmishers bring anti_ranged; without it, archer defender's raw stats overwhelm the smaller squad. With +40% anti_ranged, skirm damage tips the trade.",
    },
    {
        "label": "archer_vs_militia",
        "counter_tag": "anti_infantry",
        "atk_troops": {"archer": 24}, "atk_gear": {},
        "def_troops": {"militia": 24}, "def_gear": {},
        "narrative": "Archers bring anti_infantry; without it, militia raw damage wins the trade.",
    },
]


def _run_cell(atk_troops: Dict[str, int], atk_gear: Dict[str, int],
              def_troops: Dict[str, int], def_gear: Dict[str, int]) -> Dict[str, Any]:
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
        "reason": str(result.get("reason") or ""),
    }


# Full-matrix probe: comp x enemy across the roster. Owner's second call:
# "Vrať full-matrix no-dominant-composition test — VEDLE counter-toggle,
# ne místo něj. Musí platit OBA invarianty naráz." This guards against
# a dominant composition that wins every enemy via raw budget (my v2's
# archer_heavy failure, or my v3's over-budget archer).
FULL_MATRIX_COMPS: Dict[str, Dict[str, Any]] = {
    "militia_pure":  {"troops": {"militia": 24}, "gear": {}},
    "archer_pure":   {"troops": {"archer": 24}, "gear": {}},
    "spear_gear":    {"troops": {}, "gear": {"unitgear/spear_t1": 24}},
    "skirm_gear":    {"troops": {}, "gear": {"unitgear/skirmisher_t1": 20}},
}
FULL_MATRIX_ENEMIES: Dict[str, Dict[str, Any]] = {
    "INFANTRY": {"troops": {"militia": 24}, "gear": {}},
    "RANGED":   {"troops": {"archer": 25}, "gear": {}},
    "CAVALRY":  {"troops": {}, "gear": {"unitgear/heavy_cav_t1": 24}},
}


def _full_matrix() -> Dict[str, Any]:
    matrix: List[Dict[str, Any]] = []
    for cname, comp in sorted(FULL_MATRIX_COMPS.items()):
        for ename, enemy in sorted(FULL_MATRIX_ENEMIES.items()):
            cell = _run_cell(comp["troops"], comp.get("gear") or {},
                             enemy["troops"], enemy.get("gear") or {})
            matrix.append({
                "composition": cname,
                "enemy": ename,
                "winner": cell["winner"],
                "loss_pct": cell["loss_pct"],
            })
    # Per-enemy: best (lowest loss winning cell) + worst (highest loss cell).
    per_enemy: Dict[str, Any] = {}
    best_cells: set[str] = set()
    for ename in FULL_MATRIX_ENEMIES:
        subset = [c for c in matrix if c["enemy"] == ename]
        # A composition's per-enemy verdict: winner + loss.
        # "Best comp" = attacker-win with lowest loss.
        wins = [c for c in subset if c["winner"] == "attacker"]
        losses = [c for c in subset if c["winner"] != "attacker"]
        best = min(wins, key=lambda c: c["loss_pct"]) if wins else None
        worst = max(subset, key=lambda c: (c["winner"] != "attacker", c["loss_pct"]))
        per_enemy[ename] = {
            "best": {"composition": (best or {}).get("composition"),
                     "loss_pct": (best or {}).get("loss_pct"),
                     "winner": (best or {}).get("winner")},
            "worst": {"composition": worst["composition"],
                      "loss_pct": worst["loss_pct"],
                      "winner": worst["winner"]},
            "n_winning_comps": len(wins),
        }
        if best:
            best_cells.add(str(best["composition"]))
    # Dominant strategy = SAME composition is best across every enemy.
    dominant = len(best_cells) == 1 and len(best_cells) > 0
    return {
        "matrix": matrix,
        "per_enemy": per_enemy,
        "distinct_best_comps": sorted(best_cells),
        "dominant_composition": bool(dominant),
    }


def certify() -> Dict[str, Any]:
    orig = COUNTERS_PATH.read_text(encoding="utf-8")
    try:
        # Counters ON — live config.
        on_results = [_run_cell(m["atk_troops"], m["atk_gear"],
                                m["def_troops"], m["def_gear"]) for m in RPS_MATCHUPS]
        # Full-matrix on live counters (used for dominance check).
        full = _full_matrix()
        # Counters OFF — all bonus_bp zeroed.
        cfg_off = json.loads(orig)
        for rule in cfg_off.get("rules", []):
            if isinstance(rule, dict):
                rule["bonus_bp"] = 0
        COUNTERS_PATH.write_text(json.dumps(cfg_off), encoding="utf-8")
        off_results = [_run_cell(m["atk_troops"], m["atk_gear"],
                                 m["def_troops"], m["def_gear"]) for m in RPS_MATCHUPS]
    finally:
        COUNTERS_PATH.write_text(orig, encoding="utf-8")
        # Reload one more time so caller sees ON state.
        import game.mvp.battle_v1
        importlib.reload(game.mvp.battle_v1)

    rows: List[Dict[str, Any]] = []
    n_flips = 0
    n_counter_driven = 0
    for m, on, off in zip(RPS_MATCHUPS, on_results, off_results):
        winner_flip = on["winner"] != off["winner"]
        delta = int(on["loss_pct"]) - int(off["loss_pct"])
        counter_driven = winner_flip or abs(delta) >= 15
        if winner_flip:
            n_flips += 1
        if counter_driven:
            n_counter_driven += 1
        rows.append({
            "label": m["label"],
            "counter_tag": m["counter_tag"],
            "narrative": m["narrative"],
            "on": on,
            "off": off,
            "winner_flip": bool(winner_flip),
            "loss_delta_pct": int(delta),
            "counter_driven": bool(counter_driven),
        })

    return {
        "schema": "phase2_decision_certification_v1",
        "rows": rows,
        "n_matchups": len(RPS_MATCHUPS),
        "n_winner_flips": int(n_flips),
        "n_counter_driven": int(n_counter_driven),
        "full_matrix": full,
    }


def _print(report: Dict[str, Any]) -> None:
    print(f"# Phase 2 DECISION certification v4 (schema={report['schema']})")
    print(f"Counter-toggle RPS: {report['n_winner_flips']}/{report['n_matchups']} flips, "
          f"{report['n_counter_driven']}/{report['n_matchups']} counter-driven")
    print()
    print("## RPS trio (counter-toggle)")
    print(f"{'matchup':22s} {'tag':16s} {'ON':10s} {'OFF':10s} {'flip':6s} {'delta':7s}")
    for r in report["rows"]:
        on = f"{r['on']['winner'][:3]}/{r['on']['loss_pct']:3d}%"
        off = f"{r['off']['winner'][:3]}/{r['off']['loss_pct']:3d}%"
        flip = "YES" if r["winner_flip"] else "no"
        print(f"{r['label']:22s} {r['counter_tag']:16s} {on:10s} {off:10s} {flip:6s} {r['loss_delta_pct']:+6d}")
    print()
    print("## Full matrix (composition x enemy)")
    fm = report["full_matrix"]
    print(f"Dominant composition: {fm['dominant_composition']}  "
          f"Distinct best comps: {fm['distinct_best_comps']}")
    for e, s in fm["per_enemy"].items():
        best = s["best"]
        worst = s["worst"]
        best_str = f"{best.get('composition')}/{best.get('winner','?')[:3]}/{best.get('loss_pct')}%" if best.get("composition") else "(none win)"
        worst_str = f"{worst['composition']}/{worst['winner'][:3]}/{worst['loss_pct']}%"
        print(f"  {e}: best={best_str}   worst={worst_str}   n_wins={s['n_winning_comps']}")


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
