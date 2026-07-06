"""Deep progression autoplayer (Phase E): extended player_flow run with second+third loop metrics."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.player_60min_autoplayer_v1 import run_autoplayer

_SCHEMA = "deep_progression_autoplayer_v1"
_PASS = "DEEP_PROGRESSION_READY"
_FAIL = "DEEP_PROGRESSION_BLOCKED"


def second_loop_metrics(m: dict) -> dict[str, int]:
    return {
        "market_actions": int(m.get("market_actions") or 0),
        "dungeon_actions": int(m.get("dungeon_actions") or 0),
        "salvage_actions": int(m.get("salvage_actions") or 0),
        "craft_actions": int(m.get("craft_actions") or 0),
    }


def classify(m: dict) -> tuple[str, bool]:
    fails: list[str] = []
    if int(m.get("idle_steps") or 0) > 0:
        fails.append(f"idle_steps={m.get('idle_steps')}")
    if int(m.get("command_rejections") or 0) > 2:
        fails.append(f"command_rejections={m.get('command_rejections')}")
    if int(m.get("quests_advanced") or 0) < 5:
        fails.append(f"quests_advanced={m.get('quests_advanced')}")
    if int(m.get("rewards_claimed") or 0) < 3:
        fails.append(f"rewards_claimed={m.get('rewards_claimed')}")
    sl = second_loop_metrics(m)
    for key in ("market_actions", "dungeon_actions", "salvage_actions", "craft_actions"):
        if int(sl.get(key) or 0) < 1:
            fails.append(f"{key}=0")
    ok = not fails
    return (_PASS if ok else _FAIL, ok)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=200)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--report-dir", default=str(ROOT / "reports" / "deep_progression_autoplay"))
    args = ap.parse_args(argv)
    base = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "deep_progression_v1")
    workdir = guard_repo_write((base / f"run_{uuid.uuid4().hex[:8]}").resolve())
    report_dir = guard_repo_write(Path(args.report_dir).resolve())
    report_dir.mkdir(parents=True, exist_ok=True)

    doc = run_autoplayer(workdir=workdir, max_steps=int(args.steps))
    metrics = doc.get("metrics") or {}
    verdict, ok = classify(metrics)
    out = {
        "schema": _SCHEMA,
        "ok": ok,
        "verdict": verdict,
        "metrics": metrics,
        "second_loop": second_loop_metrics(metrics),
        "notes": doc.get("notes"),
        "reason": doc.get("reason"),
    }
    (report_dir / "deep_progression_report.json").write_text(canonical_dumps(out) + "\n", encoding="utf-8")
    print(canonical_dumps({"schema": f"{_SCHEMA}_result", "ok": ok, "verdict": verdict, "metrics": out["metrics"]}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
