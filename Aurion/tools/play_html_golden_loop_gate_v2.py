#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Play.html golden-loop gate v2 (Blok v646) — player_flow-DRIVEN loop.

v1 proved the served API loop (build→train→scout→raid→reports). v2 asserts the SERVER player_flow
actually drives that loop: a well-formed current_goal exists, latest_results carries the truthful
TRAIN_FINISHED, the server recommends a raid once the army is ready, and the /api/game/player_flow
endpoint returns the same contract. It reuses v1's run_gate (which now captures the flow steps) and
verdicts specifically on them.

Outputs: reports/play_html_golden_loop_v2.json / .md
Verdict: PLAY_HTML_GOLDEN_LOOP_V2_PASS / _FAIL ; exit 0 on pass.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.play_html_golden_loop_gate_v1 import run_gate, ROOT

_FLOW_STEPS = (
    "player_flow_present",
    "player_flow_results_has_train",
    "player_flow_recommends_raid",
    "player_flow_endpoint",
)


def main(argv: list[str] | None = None) -> int:
    from aurion_core.path_policy import guard_repo_write
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    args = ap.parse_args(argv)
    wd = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "play_html_golden_loop_v2")
    wd = guard_repo_write(wd.resolve())

    doc = run_gate(workdir=wd)
    by = {s["name"]: s for s in doc.get("steps", [])}
    flow_steps = [by[n] for n in _FLOW_STEPS if n in by]
    # The whole loop must pass AND the flow-specific steps must pass.
    ok = bool(doc.get("ok")) and all(s.get("ok") for s in flow_steps) and len(flow_steps) == len(_FLOW_STEPS)
    out = {
        "schema": "play_html_golden_loop_v2",
        "ok": ok,
        "verdict": "PLAY_HTML_GOLDEN_LOOP_V2_PASS" if ok else "PLAY_HTML_GOLDEN_LOOP_V2_FAIL",
        "flow_steps": flow_steps,
        "all_steps": doc.get("steps", []),
        "failed_steps": [s["name"] for s in doc.get("steps", []) if not s["ok"]],
    }
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "play_html_golden_loop_v2.json").write_text(json.dumps(out, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    lines = [f"# Play.html Golden Loop v2 (player_flow-driven) — {out['verdict']}", ""]
    for s in out["all_steps"]:
        lines.append(f"- [{'PASS' if s['ok'] else 'FAIL'}] **{s['name']}** — {s['detail']}")
    (reports / "play_html_golden_loop_v2.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"[PLAY_HTML_GOLDEN_LOOP_V2] {out['verdict']}")
    for s in flow_steps:
        print(f"  [{'PASS' if s['ok'] else 'FAIL'}] {s['name']} — {s['detail']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
