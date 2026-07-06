r"""Analyze an OPS bundle (zip or folder) and print compact, actionable metrics.

Use this when you send an ops.zip from a real run.
It extracts winrate / loot / battle frequency without re-running the simulation.

Windows examples:
  python .\tools\ops_analyze.py --ops-zip ops.zip
  python .\tools\ops_analyze.py --ops-dir path\to\workdir

Expected layout (either extracted or in zip):
  ops/ledger_index.json
  reports/battle_event_*.json

Output
- summary JSON printed to stdout
- optional --out writes the same JSON to a file
"""
from __future__ import annotations

import argparse
import json
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write


def _read_json(p: Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def _iter_battle_events(rep_dir: Path) -> List[Path]:
    if not rep_dir.exists():
        return []
    return sorted(rep_dir.glob("battle_event_*.json"))


def _summarize_battles(paths: List[Path]) -> Dict[str, Any]:
    battles = 0
    att_wins = 0
    def_wins = 0
    loot_tot: List[float] = []
    loot_zero = 0
    by_actor: Dict[str, int] = {}
    min_tick = None
    max_tick = None

    for fp in paths:
        d = _read_json(fp)
        battles += 1
        t = d.get("tick")
        if isinstance(t, int):
            if min_tick is None or t < min_tick:
                min_tick = t
            if max_tick is None or t > max_tick:
                max_tick = t

        w = d.get("winner")
        if w == "ATTACKER":
            att_wins += 1
        elif w == "DEFENDER":
            def_wins += 1

        loot = d.get("loot") or {}
        if isinstance(loot, dict):
            lt = 0.0
            for r in ("wood", "clay", "iron", "food"):
                v = loot.get(r, 0)
                if isinstance(v, (int, float)):
                    lt += float(v)
            loot_tot.append(lt)
            if lt <= 0.0:
                loot_zero += 1

        actor = d.get("actor_player_id")
        if isinstance(actor, str) and actor:
            by_actor[actor] = by_actor.get(actor, 0) + 1

    if battles == 0:
        return {
            "schema": "ops_battle_summary_v1",
            "battles": 0,
            "error": "no battle_event_*.json found",
        }

    loot_tot_sorted = sorted(loot_tot)
    def _pct(p: float) -> float:
        if not loot_tot_sorted:
            return 0.0
        i = int(round((len(loot_tot_sorted) - 1) * p))
        i = max(0, min(len(loot_tot_sorted) - 1, i))
        return float(loot_tot_sorted[i])

    top_actors = sorted(by_actor.items(), key=lambda kv: (-kv[1], kv[0]))[:10]

    return {
        "schema": "ops_battle_summary_v1",
        "battles": int(battles),
        "tick_min": int(min_tick or 0),
        "tick_max": int(max_tick or 0),
        "winner": {
            "attacker": int(att_wins),
            "defender": int(def_wins),
            "attacker_winrate": float(att_wins) / float(battles),
        },
        "loot": {
            "avg_total": float(sum(loot_tot)) / float(len(loot_tot)) if loot_tot else 0.0,
            "median_total": _pct(0.50),
            "p90_total": _pct(0.90),
            "zero_share": float(loot_zero) / float(len(loot_tot)) if loot_tot else 0.0,
        },
        "top_actors": [{"player_id": k, "battles": int(v)} for k, v in top_actors],
    }


def _load_from_zip(zpath: Path) -> Path:
    if not zpath.exists():
        raise SystemExit(f"ops zip not found: {zpath}")
    tmp = Path(tempfile.mkdtemp(prefix="aurion_ops_"))
    with zipfile.ZipFile(zpath, "r") as zf:
        zf.extractall(tmp)
    # common structure: ops.zip contains 'ops/' and 'reports/' at root or nested under 'ops/'
    if (tmp / "ops").exists() and (tmp / "reports").exists():
        return tmp
    if (tmp / "ops" / "ops").exists() and (tmp / "ops" / "reports").exists():
        return tmp / "ops"
    return tmp


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.ops_analyze")
    ap.add_argument("--ops-zip", default="", help="path to ops.zip")
    ap.add_argument("--ops-dir", default="", help="path to extracted ops folder (containing ops/ and reports/)")
    ap.add_argument("--out", default="", help="optional output json")
    args = ap.parse_args(argv)

    if args.ops_zip:
        base = _load_from_zip(Path(args.ops_zip))
    elif args.ops_dir:
        base = Path(args.ops_dir)
    else:
        raise SystemExit("Provide --ops-zip or --ops-dir")

    ev_paths = _iter_battle_events(base / "reports")
    summary = _summarize_battles(ev_paths)

    print(canonical_dumps(summary))
    if args.out:
        guard_repo_write(Path(args.out)).write_text(canonical_dumps(summary) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
