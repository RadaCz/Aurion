#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""First-hour balance probe (v660) — measure the early pacing and surface the combat-balance gap.

Runs the 60min autoplayer (which follows the SERVER player_flow) and checks the early-game pacing
against game/content/balance_first_hour_v1.json: how fast the player builds / trains / scouts, that
the loop never idles, and that friction (rejected commands) stays low.

Separately, it measures the starter NPC's effective defense vs an early army so the combat-balance gap
(why a successful first raid is not yet reachable) is EXPLICIT and tracked — fixing it (a weak first
camp) is a golden-affecting tuning task, so the probe reports it rather than failing on it.

Verdict: FIRST_HOUR_BALANCE_PASS / _FAIL ; outputs reports/balance_first_hour_v1.json/.md ; exit 0/1.
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "game" / "content" / "balance_first_hour_v1.json"


def _effective_defense(troops: Dict[str, Any]) -> int:
    try:
        return int(troops.get("militia") or 0) + 2 * int(troops.get("archer") or 0) + int(troops.get("scout") or 0)
    except (TypeError, ValueError):
        return 0


def _starter_npc_defense() -> int:
    from game.mvp.tick_runner import init_workdir, run
    d = Path(tempfile.mkdtemp())
    gw = d / "gw"
    try:
        init_workdir(str(gw), seed=1, season_length_ticks=1000)
        run(str(gw), contract_path=str(ROOT / "game" / "contracts" / "game_contract_v0.json"), ticks=2)
        vs = json.loads((gw / "villages.json").read_text(encoding="utf-8")).get("villages", {})
        for vid, v in vs.items():
            if "npc" in str(v.get("owner_id") or "") or "npc" in str(vid):
                return _effective_defense(v.get("troops") if isinstance(v.get("troops"), dict) else {})
        return 0
    finally:
        shutil.rmtree(d, ignore_errors=True)


def run_probe(*, steps: int = 45) -> Dict[str, Any]:
    from tools.player_60min_autoplayer_v1 import run_autoplayer

    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    d = Path(tempfile.mkdtemp())
    try:
        auto = run_autoplayer(workdir=d / "auto", max_steps=int(steps))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    m = auto.get("metrics", {})

    checks = []

    def chk(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    def _le(metric: str, limit_key: str) -> None:
        v = m.get(metric)
        lim = cfg.get(limit_key)
        chk(metric, v is not None and v <= lim, f"{v} (<= {lim})")

    _le("time_to_first_build", "max_ticks_to_first_build")
    _le("time_to_first_train", "max_ticks_to_first_train")
    _le("time_to_first_scout", "max_ticks_to_first_scout")
    if "max_ticks_to_first_raid" in cfg:
        _le("time_to_first_raid", "max_ticks_to_first_raid")
    chk("idle_steps", int(m.get("idle_steps") or 0) <= int(cfg.get("max_idle_steps", 0)),
        f"{m.get('idle_steps')} (<= {cfg.get('max_idle_steps')})")
    rate = (int(m.get("command_rejections") or 0) / max(1, int(m.get("steps") or 1)))
    chk("rejection_rate", rate <= float(cfg.get("max_rejection_rate", 1.0)), f"{rate:.3f} (<= {cfg.get('max_rejection_rate')})")
    chk("feed_results", int(m.get("feed_results_count") or 0) >= int(cfg.get("min_feed_results", 1)),
        f"{m.get('feed_results_count')}")
    # Depth: the first hour must actually progress the quest chain (steps + territory + rewards), not
    # just close the first loop, and must NOT farm one camp.
    def _ge(metric: str, key: str) -> None:
        if key in cfg:
            chk(metric, int(m.get(metric) or 0) >= int(cfg.get(key)), f"{m.get(metric)} (>= {cfg.get(key)})")
    _ge("quests_advanced", "min_quests_advanced")
    _ge("tiles_claimed", "min_tiles_claimed")
    _ge("rewards_claimed", "min_rewards_claimed")
    if "max_raid_count" in cfg:
        chk("raid_count", int(m.get("raid_count") or 0) <= int(cfg.get("max_raid_count")),
            f"{m.get('raid_count')} (<= {cfg.get('max_raid_count')})")

    # Combat-balance measurement (reported, not a pass/fail gate — it is a golden-affecting tuning item).
    npc_def = _starter_npc_defense()
    target_def = int((cfg.get("raid_balance") or {}).get("first_camp_target_defense") or 6)
    balance = {
        "starter_npc_effective_defense": npc_def,
        "first_camp_target_defense": target_def,
        "first_raid_reachable_early": npc_def <= target_def,
        "note": ("OK: starter camp is beatable early" if npc_def <= target_def
                 else f"GAP: starter NPC defense {npc_def} >> target {target_def} -> needs a weak first camp (golden regen)"),
    }

    ok = all(c["ok"] for c in checks)
    return {
        "schema": "balance_first_hour_v1",
        "ok": ok,
        "verdict": "FIRST_HOUR_BALANCE_PASS" if ok else "FIRST_HOUR_BALANCE_FAIL",
        "checks": checks,
        "metrics": m,
        "raid_balance": balance,
    }


def main(argv: list[str] | None = None) -> int:
    from aurion_core.path_policy import guard_repo_write
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=45)
    args = ap.parse_args(argv)
    doc = run_probe(steps=int(args.steps))
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    guard_repo_write(Path(reports / "balance_first_hour_v1.json").resolve()).write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    guard_repo_write(Path(reports / "balance_first_hour_v1.md").resolve()).write_text(
        f"# First-Hour Balance — {doc['verdict']}\n\n"
        + "\n".join(f"- [{'PASS' if c['ok'] else 'FAIL'}] **{c['name']}** — {c['detail']}" for c in doc["checks"])
        + f"\n\n## Combat balance\n- {doc['raid_balance']['note']}\n", encoding="utf-8")
    print(f"[FIRST_HOUR_BALANCE] {doc['verdict']}")
    for c in doc["checks"]:
        print(f"  [{'PASS' if c['ok'] else 'FAIL'}] {c['name']} — {c['detail']}")
    print(f"  raid_balance: {doc['raid_balance']['note']}")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
