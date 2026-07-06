#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Content arc autoplayer — proves Act I→II within bounded steps via player_flow."""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.player_60min_autoplayer_v1 import run_autoplayer

_SCHEMA = "content_arc_autoplayer_v1"
_PASS = "CONTENT_ARC_TRANSITION_PASS"
_FAIL = "CONTENT_ARC_TRANSITION_FAIL"


def classify(*, first_act2_step: int | None, idle_steps: int, raids: int, max_steps: int) -> tuple[str, bool, list[str]]:
    fails: list[str] = []
    if first_act2_step is None:
        fails.append("never_reached_act_2")
    elif int(first_act2_step) > int(max_steps):
        fails.append(f"act2_too_late_step={first_act2_step}")
    if int(idle_steps) > 0:
        fails.append(f"idle_steps={idle_steps}")
    if int(raids) < 1:
        fails.append("no_raid")
    ok = not fails
    return (_PASS if ok else _FAIL, ok, fails)


def run_content_arc_autoplayer(*, workdir: Path, max_steps: int = 200) -> dict:
    arc_trace: List[Dict[str, Any]] = []
    first_act2: int | None = None

    def _on_step(status: Dict[str, Any], metrics: Dict[str, Any]) -> None:
        nonlocal first_act2
        arc = status.get("content_arc") if isinstance(status.get("content_arc"), dict) else {}
        act = int(arc.get("act") or 0)
        step = int(metrics.get("steps") or 0)
        arc_trace.append({"step": step, "act": act, "act_id": arc.get("act_id")})
        if first_act2 is None and act >= 2:
            first_act2 = step

    doc = run_autoplayer(workdir=workdir, max_steps=int(max_steps), on_step=_on_step)
    m = doc.get("metrics") if isinstance(doc.get("metrics"), dict) else {}
    verdict, ok, fails = classify(
        first_act2_step=first_act2,
        idle_steps=int(m.get("idle_steps") or 0),
        raids=int(m.get("raid_count") or 0),
        max_steps=int(max_steps),
    )
    return {
        "schema": _SCHEMA,
        "ok": ok,
        "verdict": verdict,
        "failed": fails,
        "first_act2_step": first_act2,
        "max_steps": int(max_steps),
        "autoplayer": {
            "ok": bool(doc.get("ok")),
            "verdict": doc.get("verdict"),
            "reason": doc.get("reason"),
        },
        "metrics": m,
        "arc_trace_tail": arc_trace[-8:],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=200)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--report-dir", default=str(ROOT / "reports" / "content_arc_autoplay"))
    args = ap.parse_args(argv)
    base = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "content_arc_autoplay_v1")
    workdir = guard_repo_write((base / f"run_{uuid.uuid4().hex[:8]}").resolve())
    report_dir = guard_repo_write(Path(args.report_dir).resolve())
    report_dir.mkdir(parents=True, exist_ok=True)

    doc = run_content_arc_autoplayer(workdir=workdir, max_steps=int(args.steps))
    (report_dir / "content_arc_autoplay.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(
        canonical_dumps(
            {
                "schema": f"{_SCHEMA}_result",
                "ok": doc["ok"],
                "verdict": doc["verdict"],
                "first_act2_step": doc["first_act2_step"],
                "failed": doc["failed"],
            }
        )
    )
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
