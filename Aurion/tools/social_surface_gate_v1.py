#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Social surface gate — deterministic rank + rival projection (read layer)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from game.mvp.social_surface_v1 import build_social_surface
from game.mvp.tick_runner import init_workdir

_SCHEMA = "social_surface_gate_v1"
_PASS = "SOCIAL_SURFACE_PASS"
_FAIL = "SOCIAL_SURFACE_FAIL"


def _seed_scores(gwd: Path) -> None:
    stats = {
        "players": {
            "player_alpha": {"total_loot": 100, "wins": 2, "npc_tier1_wins": 1},
            "player_beta": {"total_loot": 50, "wins": 1, "npc_tier1_wins": 0},
            "player_gamma": {"total_loot": 10, "wins": 0, "npc_tier1_wins": 0},
            "player_test": {"total_loot": 55, "wins": 2, "npc_tier1_wins": 1},
        }
    }
    villages = {
        "villages": {
            "v_alpha": {"owner_id": "player_alpha", "x": 0, "y": 0, "buildings": {"farm": 2}, "troops": {"militia": 3}, "resources": {"wood": 50}},
            "v_beta": {"owner_id": "player_beta", "x": 5, "y": 0, "buildings": {"farm": 1}, "troops": {"militia": 2}, "resources": {"wood": 30}},
            "v_gamma": {"owner_id": "player_gamma", "x": 10, "y": 0, "buildings": {}, "troops": {"militia": 1}, "resources": {"wood": 10}},
            "v_test": {"owner_id": "player_test", "x": 1, "y": 1, "buildings": {"farm": 1}, "troops": {"militia": 1}, "resources": {"wood": 20}},
        }
    }
    (gwd / "player_stats.json").write_text(canonical_dumps(stats) + "\n", encoding="utf-8")
    (gwd / "villages.json").write_text(canonical_dumps(villages) + "\n", encoding="utf-8")


def run_social_surface_gate(*, workdir: Path) -> dict:
    gwd = workdir / "game_work"
    if gwd.exists():
        shutil.rmtree(gwd)
    gwd.mkdir(parents=True)
    init_workdir(str(gwd), seed=7, season_length_ticks=500)
    _seed_scores(gwd)

    pid = "player_test"
    vid = "v_test"
    a = build_social_surface(str(gwd), player_id=pid, village_id=vid)
    b = build_social_surface(str(gwd), player_id=pid, village_id=vid)

    fails: list[str] = []
    if a.get("schema") != "social_surface_v1":
        fails.append("bad_schema")
    if canonical_dumps(a) != canonical_dumps(b):
        fails.append("rank_not_deterministic")
    if int(a.get("rank") or 0) != 2:
        fails.append(f"expected_rank_2_got_{a.get('rank')}")
    if int(a.get("players_total") or 0) != 4:
        fails.append("players_total")
    if int(a.get("gap_to_leader") or 0) <= 0:
        fails.append("gap_to_leader")
    if not a.get("headline"):
        fails.append("headline_missing")
    if not isinstance(a.get("top_players"), list) or len(a["top_players"]) < 2:
        fails.append("top_players")
    rival = a.get("rival_nearby")
    if not isinstance(rival, dict) or not rival.get("player_id"):
        fails.append("rival_nearby")

    # Score bump must move rank deterministically.
    stats_path = gwd / "player_stats.json"
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    stats["players"][pid] = {"total_loot": 500, "wins": 10, "npc_tier1_wins": 5}
    stats_path.write_text(canonical_dumps(stats) + "\n", encoding="utf-8")
    c = build_social_surface(str(gwd), player_id=pid, village_id=vid)
    if int(c.get("rank") or 0) != 1:
        fails.append(f"expected_rank_1_after_bump_got_{c.get('rank')}")
    if int(c.get("gap_to_leader") or 0) != 0:
        fails.append("leader_should_have_zero_gap")

    ok = not fails
    return {
        "schema": _SCHEMA,
        "ok": ok,
        "verdict": _PASS if ok else _FAIL,
        "failed": fails,
        "rank_before": int(a.get("rank") or 0),
        "rank_after": int(c.get("rank") or 0),
        "players_total": int(a.get("players_total") or 0),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--report-dir", default=str(ROOT / "reports" / "social_surface_gate_v1"))
    args = ap.parse_args(argv)
    base = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "social_surface_gate_v1")
    workdir = guard_repo_write((base / f"run_{uuid.uuid4().hex[:8]}").resolve())
    report_dir = guard_repo_write(Path(args.report_dir).resolve())
    report_dir.mkdir(parents=True, exist_ok=True)

    doc = run_social_surface_gate(workdir=workdir)
    (report_dir / "social_surface_gate.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(canonical_dumps({"schema": f"{_SCHEMA}_result", **{k: doc[k] for k in ("ok", "verdict", "failed", "rank_before", "rank_after")}}))
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
