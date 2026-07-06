"""Balance loop helper (OPS-only).

Purpose
- Run blackout tests in a repeatable way.
- Append compact metrics into a history JSONL.
- Print a short, concrete tuning digest.

This tool does not change game truth.

Windows examples:
  python .\tools\balance_loop.py --profile balance --reset
  python .\tools\balance_loop.py --profile balance --reset --auto-scale

Why auto-scale exists
---------------------
On Windows (Defender/indexer) and on slower disks, large blackout runs can look
"stuck". Auto-scale runs a short warmup to estimate ticks/s, then chooses bots
and ticks so the run finishes within a wall-time budget.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

# ensure repo root on sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.metrics_history import append_jsonl, stable_run_id


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _pick(metrics: Dict[str, Any]) -> Dict[str, Any]:
    combat = metrics.get("combat") or {}
    econ = metrics.get("economy") or {}
    cmds = metrics.get("commands") or {}
    ops = metrics.get("ops") or {}
    out: Dict[str, Any] = {
        "schema": "balance_snapshot_v2",
        "profile": str(metrics.get("profile") or ""),
        "seed": int(metrics.get("seed") or 0),
        "ticks": int(metrics.get("ticks") or 0),
        "end_tick": int(metrics.get("end_tick") or 0),
        "bots": int(((metrics.get("players") or {}).get("bots") or 0)),
        "combat": {
            "battles": int(combat.get("battles") or 0),
            "attacker_winrate": float(combat.get("attacker_winrate") or 0.0),
            "avg_loot_total": float(combat.get("avg_loot_total") or 0.0),
            "median_loot_total": float(combat.get("median_loot_total") or 0.0),
        },
        "economy": {
            "avg_resources": (econ.get("avg_resources") or {}),
            "resource_cap": int(econ.get("resource_cap") or 0),
            "cap_pressure_index": float(econ.get("cap_pressure_index") or 0.0),
        },
        "commands": {
            "written_total": int(cmds.get("written_total") or 0),
            "rejected": int(cmds.get("rejected") or 0),
            "rejected_ratio": float(cmds.get("rejected_ratio") or 0.0),
        },
        "ops": {
            "ticks_per_second": float(ops.get("ticks_per_second") or 0.0),
            "wall_seconds": float(ops.get("wall_seconds") or 0.0),
        },
        "suggestions": metrics.get("suggestions") or [],
    }
    out["run_id"] = stable_run_id(
        out["profile"], out["seed"], out["ticks"], out["bots"], out["end_tick"]
    )
    return out


def _digest(snapshot: Dict[str, Any]) -> List[str]:
    lines: List[str] = []
    c = snapshot["combat"]
    e = snapshot["economy"]
    m = snapshot["commands"]
    o = snapshot["ops"]

    wr = float(c["attacker_winrate"])
    cp = float(e["cap_pressure_index"])
    rr = float(m["rejected_ratio"])

    lines.append(f"combat.attacker_winrate={wr:.3f}")
    lines.append(f"combat.avg_loot_total={float(c['avg_loot_total']):.1f}")
    lines.append(f"combat.median_loot_total={float(c['median_loot_total']):.1f}")
    lines.append(f"economy.cap_pressure_index={cp:.3f}")
    lines.append(f"commands.rejected_ratio={rr:.3f}")
    lines.append(f"ops.ticks_per_second={float(o['ticks_per_second']):.3f}")
    lines.append(f"ops.wall_seconds={float(o['wall_seconds']):.1f}")

    # rule-based tuning hints
    if wr > 0.85:
        lines.append(
            "TUNE: attacker_winrate high: set attack_cooldown_ticks>0, lower morale_damage_multiplier, raise NPC troops"
        )
    if wr < 0.35:
        lines.append(
            "TUNE: attacker_winrate low: raise starter units or reduce NPC troops"
        )
    if cp >= 0.50:
        lines.append(
            "TUNE: cap pressure: raise resource_cap or lower resource_rate_per_tick"
        )
    if rr >= 0.20:
        lines.append("TUNE: rejection ratio: policy too aggressive or caps too tight")

    return lines


_PROGRESS_RE = re.compile(r"\[AURION\] BLACKOUT PROGRESS .*?ticks_per_second['\"]?:\s*([0-9.]+)")


def _estimate_tps(warmup_stdout: str) -> float:
    # take the LAST ticks_per_second observed
    tps = 0.0
    for m in _PROGRESS_RE.finditer(warmup_stdout):
        try:
            tps = float(m.group(1))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print('[OPS_WARN] tools swallowed exception', str(e))
            continue
    return float(tps)


def _run_blackout_capture(cmd: List[str]) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    out = (p.stdout or "") + (p.stderr or "")
    return int(p.returncode), out


def _auto_scale(profile: str, workdir: str, reset: bool, base_bots: int, base_ticks: int, target_wall: float) -> tuple[int, int, float]:
    """Return (bots, ticks, est_tps) that should finish within target_wall.

    Strategy:
    - warmup for 200 ticks with base bots
    - estimate ticks/s
    - if predicted wall for base run exceeds target_wall, reduce bots first
      (bots has biggest impact), then reduce ticks as last resort.
    """

    # Longer warmup: ticks/s on Windows tends to decline as JSON files grow.
    # A short warmup overestimates throughput and causes timeouts.
    if base_ticks <= 0:
        warmup_ticks = 300
    else:
        warmup_ticks = max(200, min(400, int(base_ticks) // 2))
    bots = max(10, int(base_bots))

    # Warmup run into a separate workdir so it doesn't pollute real report.
    warm_wd = f"{workdir}_warmup"
    cmd = [
        sys.executable,
        os.path.join(ROOT, "tools", "blackout_test.py"),
        "--profile",
        profile,
        "--workdir",
        warm_wd,
        "--ticks",
        str(int(warmup_ticks)),
        "--bots",
        str(int(bots)),
        "--progress-every",
        "50",
        "--max-wall-seconds",
        str(float(max(120.0, min(300.0, target_wall / 3.0)))),
    ]
    if reset:
        cmd.append("--reset")

    rc, out = _run_blackout_capture(cmd)
    est_tps = _estimate_tps(out)

    # If warmup failed, fall back to conservative numbers.
    if rc != 0 or est_tps <= 0.05:
        return max(10, min(base_bots, 30)), max(200, min(base_ticks, 600)), 0.0

    # Predict wall time for the requested run.
    ticks = int(base_ticks) if int(base_ticks) > 0 else 1000
    # Conservative safety factor: throughput usually declines during the run.
    safety = 0.65 if str(profile) in {"balance", "soak", "load"} else 0.80
    est_tps_safe = max(0.01, float(est_tps) * float(safety))
    pred_wall = float(ticks) / float(est_tps_safe)

    # Reduce bots to fit target wall.
    if pred_wall > target_wall:
        # Assume roughly linear cost in bots (dominant factor is command volume).
        bots0 = int(bots)
        scale = float(target_wall) / float(pred_wall)
        bots = max(10, int(bots0 * max(0.25, scale)))
        pred_wall = float(pred_wall) * float(bots) / max(1.0, float(bots0))

    # If still too slow, reduce ticks.
    if pred_wall > target_wall:
        ticks = max(200, int(float(target_wall) * float(est_tps_safe) * 0.90))

    return int(bots), int(ticks), float(est_tps)


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.balance_loop")
    ap.add_argument("--profile", default="balance", choices=["smoke", "balance", "load", "soak"])
    ap.add_argument("--workdir", default="game_work_blackout")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--ticks", type=int, default=0, help="override blackout ticks (0=profile default)")
    ap.add_argument("--bots", type=int, default=0, help="override blackout bots (0=profile default)")
    ap.add_argument("--progress-every", type=int, default=0, help="print progress every N ticks (0=auto)")
    ap.add_argument("--max-wall-seconds", type=float, default=0.0, help="abort blackout if it exceeds this wall time (0=disabled)")

    ap.add_argument("--auto-scale", action="store_true", help="run short warmup and choose bots/ticks to fit wall budget")
    ap.add_argument("--target-wall-seconds", type=float, default=600.0, help="auto-scale target wall time (seconds)")

    args = ap.parse_args(argv)

    # base params
    base_ticks = int(args.ticks)
    base_bots = int(args.bots)

    # choose sane defaults for balance
    if args.profile == "balance":
        if base_ticks <= 0:
            base_ticks = 1000
        if base_bots <= 0:
            base_bots = 50
    elif args.profile == "soak":
        if base_ticks <= 0:
            base_ticks = 3000
        if base_bots <= 0:
            base_bots = 50

    # auto-scale
    if args.auto_scale:
        bots, ticks, est_tps = _auto_scale(
            args.profile, args.workdir, bool(args.reset), base_bots, base_ticks, float(args.target_wall_seconds)
        )
        if est_tps > 0:
            print(f"[AURION] AUTO-SCALE warmup_tps={est_tps:.3f} -> bots={bots} ticks={ticks} target_wall={float(args.target_wall_seconds):.0f}s")
        base_bots, base_ticks = bots, ticks

        # if user didn't specify max-wall, pin it to target wall + buffer
        if float(args.max_wall_seconds) <= 0.0:
            args.max_wall_seconds = float(args.target_wall_seconds) + 120.0

    # Build blackout command
    cmd = [
        sys.executable,
        os.path.join(ROOT, "tools", "blackout_test.py"),
        "--profile",
        args.profile,
        "--workdir",
        args.workdir,
        "--ticks",
        str(int(base_ticks)),
        "--bots",
        str(int(base_bots)),
    ]
    if args.reset:
        cmd.append("--reset")

    # progress default
    pe = int(args.progress_every) if int(args.progress_every) > 0 else (50 if args.profile != "smoke" else 10)
    cmd.extend(["--progress-every", str(int(pe))])

    if float(args.max_wall_seconds) > 0.0:
        cmd.extend(["--max-wall-seconds", str(float(args.max_wall_seconds))])

    # If max-wall is enabled, allow a "timeout partial" report to still exit 0
    # once we have enough ticks for a usable balance signal.
    if float(args.max_wall_seconds) > 0.0:
        min_ok = max(200, int(base_ticks) // 3)
        cmd.extend(["--min-ticks-ok", str(int(min_ok))])

    print("[AURION] BALANCE_LOOP", {"profile": args.profile, "bots": int(base_bots), "ticks": int(base_ticks)})
    sys.stdout.flush()

    p = subprocess.run(cmd, cwd=ROOT)
    # blackout_test returns 0 for PASS and also for timeout-partial when min-ticks-ok is met.
    if p.returncode != 0:
        return int(p.returncode)

    wd = Path(ROOT) / str(args.workdir)
    # Prefer full report, but fall back to TIMEOUT report (which still contains metrics).
    rep_path = wd / "reports" / f"blackout_{args.profile}.json"
    if not rep_path.exists():
        rep_path = wd / "reports" / f"blackout_{args.profile}_TIMEOUT.json"
    metrics = _read_json(rep_path)
    snap = _pick(metrics)

    hist = wd / "ops" / "blackout_history.jsonl"
    append_jsonl(hist, snap)

    for line in _digest(snap):
        print(line)

    print("HISTORY", str(hist.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
