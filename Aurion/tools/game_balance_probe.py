#!/usr/bin/env python3
"""Battle balance sanity probe (deterministic).

Purpose:
  - provide a fast guardrail against extreme PvP baselines (winrate 0.0 or 1.0)
  - keep outputs deterministic (no RNG, no wall-clock)

This is NOT a tuner. It is a guard.

Output:
  JSON artifact with winrate, avg loot, avg casualties.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.path_policy import guard_repo_write
from game.mvp.battle_v1 import resolve_battle_v1, canonical_dumps


def _read_json(p: Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def _mk_state(*, troops_atk: int, troops_def: int, resources_def: int) -> Dict[str, Any]:
    return {
        "world": {"tick": 10, "params": {"loot_percent": 30, "max_loot_percent": 100}},
        "players": {"players": {"p1": {"player_id": "p1", "name": "A"}, "p2": {"player_id": "p2", "name": "B"}}},
        "villages": {
            "villages": {
                "v1": {"village_id": "v1", "owner_id": "p1", "troops": {"militia": int(troops_atk)}, "resources": {"food": 200, "wood": 200, "iron": 200, "clay": 200}},
                "v2": {"village_id": "v2", "owner_id": "p2", "troops": {"militia": int(troops_def)}, "resources": {"food": int(resources_def), "wood": int(resources_def), "iron": int(resources_def), "clay": int(resources_def)}},
            }
        },
    }


def run_balance_probe(*, repo_root: Path, battles: int = 100) -> Dict[str, Any]:
    cfg_path = repo_root / "game" / "content" / "battle" / "tactics_v1.json"
    cfg = _read_json(cfg_path) if cfg_path.exists() else {}
    tactics_map = cfg.get("tactics") if isinstance(cfg.get("tactics"), dict) else {}
    tactics = sorted([k for k in tactics_map.keys() if isinstance(k, str)])
    if not tactics:
        tactics = ["AGGRESSIVE_PUSH", "FORTIFY_DELAY"]

    wins_att = 0
    loot_totals: List[int] = []
    cas_totals: List[int] = []
    ratio_totals: List[float] = []
    loot_max = 0
    loot_min = None
    cas_max = 0
    cas_min = None
    loot_cap_exceeded = False

    # Loot cap (deterministic): sum of defender resources.
    # If battle resolver ever exceeds this, it is a critical contract regression.
    def _loot_cap(state: Dict[str, Any]) -> int:
        v2 = (((state.get('villages') or {}).get('villages') or {}).get('v2') or {})
        res = (v2.get('resources') or {}) if isinstance(v2.get('resources'), dict) else {}
        total = 0
        for k in sorted(res.keys()):
            try:
                total += int(res.get(k) or 0)
            except (ValueError, TypeError):
                total += 0
        return int(total)

    for i in range(int(battles)):
        att_t = tactics[i % len(tactics)]
        def_t = tactics[(i * 3) % len(tactics)]
        # Deterministic troop variation.
        troops_atk = 8 + (i % 3)
        troops_def = 7 + ((i + 1) % 3)
        # Slightly richer baseline so tactics matter.
        state = _mk_state(troops_atk=troops_atk, troops_def=troops_def, resources_def=650)
        cmd = {
            "id": f"probe_{i}",
            "type": "ATTACK",
            "player_id": "p1",
            "payload": {
                "from_village_id": "v1",
                "to_village_id": "v2",
                "troops": {"militia": int(6 + (i % 3))},
                "attacker_tactic": str(att_t),
                "defender_tactic": str(def_t),
            },
            "execute_tick": 10,
        }
        res, _replay = resolve_battle_v1(state=state, attack_cmd=cmd, config={}, workdir="")
        winner = str(res.get("winner") or "")
        if winner == "attacker":
            wins_att += 1
        loot = res.get("loot") if isinstance(res.get("loot"), dict) else {}
        loot_total = sum(int(loot.get(k) or 0) for k in sorted(loot.keys()))
        loot_totals.append(int(loot_total))
        if loot_total > loot_max:
            loot_max = int(loot_total)
        if loot_min is None or int(loot_total) < int(loot_min):
            loot_min = int(loot_total)
        if int(loot_total) > int(_loot_cap(state)):
            loot_cap_exceeded = True
        al = res.get("attacker_losses") if isinstance(res.get("attacker_losses"), dict) else {}
        dl = res.get("defender_losses") if isinstance(res.get("defender_losses"), dict) else {}
        cas_total = sum(int(al.get(k) or 0) for k in sorted(al.keys())) + sum(int(dl.get(k) or 0) for k in sorted(dl.keys()))
        cas_totals.append(int(cas_total))
        total_troops = int((cmd.get('payload') or {}).get('troops', {}).get('militia') or 0) + int(troops_def)
        ratio = (float(cas_total) / float(total_troops)) if total_troops > 0 else 0.0
        ratio_totals.append(float(ratio))
        if cas_total > cas_max:
            cas_max = int(cas_total)
        if cas_min is None or int(cas_total) < int(cas_min):
            cas_min = int(cas_total)

    winrate = wins_att / float(battles) if battles else 0.0
    avg_loot = sum(loot_totals) / float(len(loot_totals)) if loot_totals else 0.0
    avg_cas = sum(cas_totals) / float(len(cas_totals)) if cas_totals else 0.0

    avg_ratio = sum(ratio_totals) / float(len(ratio_totals)) if ratio_totals else 0.0
    max_ratio = max(ratio_totals) if ratio_totals else 0.0

    return {
        "schema": "balance_probe_v1",
        "battles": int(battles),
        "winrate_attacker": float(winrate),
        "avg_loot_total": float(avg_loot),
        "avg_casualties_total": float(avg_cas),
        "avg_casualty_ratio": float(avg_ratio),
        "max_casualty_ratio": float(max_ratio),
        "min_loot_total": int(loot_min or 0),
        "max_loot_total": int(loot_max),
        "min_casualties_total": int(cas_min or 0),
        "max_casualties_total": int(cas_max),
        "loot_cap_exceeded": bool(loot_cap_exceeded),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--battles", type=int, default=100)
    ap.add_argument("--out", default="exports/balance_probe.json")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    out_path = guard_repo_write(Path(args.out))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    rep = run_balance_probe(repo_root=repo_root, battles=int(args.battles))
    out_path.write_text(canonical_dumps(rep) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
