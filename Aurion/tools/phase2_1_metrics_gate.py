from __future__ import annotations

"""Phase 2.1 metrics gate.

This gate is OPS-only. It enforces conservative thresholds on the Phase 2.1
NPC-only report so nightly runs fail-closed when the world becomes unstable.

Exit codes:
  0 PASS
  2 FAIL (threshold breach / missing inputs)
"""

import argparse
import json
from pathlib import Path
from typing import Any, Dict


def _read_json_dict(path: Path) -> Dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        return {}
    try:
        obj = json.loads(raw)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _get_float(d: Dict[str, Any], key: str) -> float:
    v = d.get(key)
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _get_int(d: Dict[str, Any], key: str) -> int:
    v = d.get(key)
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def evaluate_phase2_1_metrics(*, report: Dict[str, Any], min_tps: float, max_reject_ratio: float, min_battles: int) -> Dict[str, Any]:
    blackout = report.get("blackout")
    if not isinstance(blackout, dict):
        blackout = {}

    status = str(blackout.get("status") or "").lower()
    tps = _get_float(blackout, "ticks_per_second")
    commands_written = _get_int(blackout, "commands_written_total")
    commands_rejected = _get_int(blackout, "commands_rejected")
    battles = _get_int(blackout, "battles")

    reject_ratio = 0.0
    if commands_written > 0:
        reject_ratio = float(commands_rejected) / float(commands_written)

    ok = True
    reasons: list[str] = []

    if status != "ok":
        ok = False
        reasons.append("blackout_status_not_ok")
    if tps < float(min_tps):
        ok = False
        reasons.append("tps_below_min")
    if reject_ratio > float(max_reject_ratio):
        ok = False
        reasons.append("reject_ratio_above_max")
    if battles < int(min_battles):
        ok = False
        reasons.append("battles_below_min")

    return {
        "ok": bool(ok),
        "status": status,
        "ticks_per_second": tps,
        "commands_written_total": commands_written,
        "commands_rejected": commands_rejected,
        "reject_ratio": reject_ratio,
        "battles": battles,
        "reasons": reasons,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.phase2_1_metrics_gate")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--min-tps", type=float, default=0.8)
    ap.add_argument("--max-reject-ratio", type=float, default=0.90)
    ap.add_argument("--min-battles", type=int, default=1)
    args = ap.parse_args(argv)

    wd = Path(str(args.workdir))
    rep_path = wd / "reports" / "phase2_1_npc_only_loop.json"
    rep = _read_json_dict(rep_path)
    if not rep:
        print({"ok": False, "reason": "missing_phase2_1_report", "path": str(rep_path)})
        return 2

    verdict = evaluate_phase2_1_metrics(
        report=rep,
        min_tps=float(args.min_tps),
        max_reject_ratio=float(args.max_reject_ratio),
        min_battles=int(args.min_battles),
    )
    print(verdict)
    return 0 if bool(verdict.get("ok")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
