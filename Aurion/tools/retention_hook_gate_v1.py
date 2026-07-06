#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Retention hook gate — validates day-1/day-2 retention surface (read layer)."""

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
from game.mvp.metrics import day_id_from_tick, day_len_ticks
from game.mvp.retention_hooks_v1 import build_retention_surface
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.world_config import load_world_config, save_world_config

_SCHEMA = "retention_hook_gate_v1"
_PASS = "RETENTION_HOOK_PASS"
_FAIL = "RETENTION_HOOK_FAIL"
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"


def _run_gate(*, workdir: Path) -> dict:
    gwd = workdir / "game_work"
    if gwd.exists():
        shutil.rmtree(gwd)
    gwd.mkdir(parents=True)
    init_workdir(str(gwd), seed=42, season_length_ticks=5000)
    cfg = load_world_config(str(gwd))
    daily = cfg.get("daily") if isinstance(cfg.get("daily"), dict) else {}
    daily["v2_enabled"] = True
    daily["kinds"] = ["npc_tier1_win", "create_offer", "accept_offer"]
    cfg["daily"] = daily
    metrics = cfg.get("metrics") if isinstance(cfg.get("metrics"), dict) else {}
    metrics["day_len"] = 20
    cfg["metrics"] = metrics
    save_world_config(str(gwd), cfg)

    pid = "retention_test_player"
    for _ in range(5):
        run_tick(str(gwd), contract_path=str(CONTRACT))
    from game.mvp.tick_runner import load_state
    world, _, _ = load_state(str(gwd))
    tick = int(world.get("tick") or 0)
    day1 = day_id_from_tick(str(gwd), tick=tick)
    rs1 = build_retention_surface(
        str(gwd),
        player_id=pid,
        tick=tick,
        queues={"build": [], "train": []},
        travels=[],
        quest_rail={"label": "Test", "progress": {"current": 0, "target": 1}},
        player_flow={},
    )
    fails: list[str] = []
    if rs1.get("schema") != "retention_surface_v1":
        fails.append("bad_schema")
    if not rs1.get("daily", {}).get("enabled"):
        fails.append("daily_not_enabled")
    elif rs1["daily"].get("day_id") is not None and int(rs1["daily"]["day_id"]) != day1:
        fails.append("day_id_mismatch")
    ticks_reset = int(rs1["daily"].get("ticks_until_reset") or 0)
    if ticks_reset <= 0:
        fails.append("ticks_until_reset")

    dl = day_len_ticks(str(gwd))
    tick2 = dl + 5
    while True:
        from game.mvp.tick_runner import load_state
        world, _, _ = load_state(str(gwd))
        cur = int(world.get("tick") or 0)
        if cur >= tick2:
            break
        run_tick(str(gwd), contract_path=str(CONTRACT))
    world, _, _ = load_state(str(gwd))
    tick2 = int(world.get("tick") or 0)
    day2 = day_id_from_tick(str(gwd), tick=tick2)
    if day2 != day1 + 1:
        fails.append("day_advance_failed")
    rs2 = build_retention_surface(
        str(gwd),
        player_id=pid,
        tick=tick2,
        queues={},
        travels=[],
        quest_rail={},
        player_flow={},
    )
    d2 = rs2["daily"].get("day_id")
    if d2 is not None and int(d2) != day2:
        fails.append("day2_id")
    if rs2["daily"].get("claimed_today"):
        fails.append("day2_should_not_be_claimed")

    ok = not fails
    return {
        "schema": _SCHEMA,
        "ok": ok,
        "verdict": _PASS if ok else _FAIL,
        "failed": fails,
        "day1_id": day1,
        "day2_id": day2,
        "ticks_until_reset_day1": ticks_reset,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--report-dir", default=str(ROOT / "reports" / "retention_hook_gate_v1"))
    args = ap.parse_args(argv)
    base = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "retention_hook_v1")
    workdir = guard_repo_write((base / f"run_{uuid.uuid4().hex[:8]}").resolve())
    report_dir = guard_repo_write(Path(args.report_dir).resolve())
    report_dir.mkdir(parents=True, exist_ok=True)

    doc = _run_gate(workdir=workdir)
    (report_dir / "retention_hook_gate.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(canonical_dumps({"schema": f"{_SCHEMA}_result", **{k: doc[k] for k in ("ok", "verdict", "failed")}}))
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
