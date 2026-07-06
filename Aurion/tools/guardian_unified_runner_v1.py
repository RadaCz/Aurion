"""Guardian Unified Runner (v1)

Offline/ops runner that unifies invariant checks and optional freeze action.

Goals:
- Deterministic: tick-based, no wall-clock dependencies.
- Fail-closed: invariant report is always written.
- No silent swallow: errors become explicit ops artifacts.

Modes:
- warn: write report + guardian_action.json, return non-zero when hard violations exist
- freeze: on hard violations, freeze world.json and write guardian_action.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write


def _read_json(p: Path) -> Dict[str, Any]:
    if not p.exists():
        return {}
    obj = json.loads(p.read_text(encoding="utf-8"))
    return obj if isinstance(obj, dict) else {}


def _write_json(p: Path, obj: Dict[str, Any]) -> None:
    # Enforce ops write policy even for dev tools.
    p2 = guard_repo_write(
        p,
        extra_allowed_toplevel=(
            '_aurion_work_root',
            '_aurion_work_root_test',
            '_wr',
            '_tmp_wr',
            'tmp_workdir',
        ),
    )
    p2.parent.mkdir(parents=True, exist_ok=True)
    p2.write_text(canonical_dumps(obj) + '\n', encoding='utf-8')


def _freeze_world(workdir: Path, *, reason: str) -> Dict[str, Any]:
    world_path = workdir / "world.json"
    world = _read_json(world_path)
    tick = 0
    try:
        tick = int(world.get("tick", 0) or 0)
    except (ValueError, TypeError):
        tick = 0
    world["frozen"] = True
    world["freeze_reason"] = str(reason)
    world["freeze_tick"] = int(tick)
    _write_json(world_path, world)
    return {"tick": int(tick), "freeze_reason": str(reason)}


def run(*, workdir: str, mode: str, out: str) -> int:
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)

    # 1) Invariants (SSOT report, fail-closed)
    from tools import invariant_runner

    rc = int(invariant_runner.run(wd, out))
    report = _read_json(wd / out)
    hard_ok = bool(report.get("hard_ok", False))
    violations = report.get("violations") if isinstance(report.get("violations"), dict) else {}
    hard_list = violations.get("hard") if isinstance(violations.get("hard"), list) else []

    # 2) Action artifact
    action: Dict[str, Any] = {
        "schema": "guardian_action_v1",
        "mode": str(mode),
        "hard_ok": bool(hard_ok),
        "report_path": str(out),
        "hard_violations": hard_list[:25],
        "world_frozen": False,
    }

    if (not hard_ok) and str(mode) == "freeze":
        fr = _freeze_world(wd, reason="guardian_invariant")
        action["world_frozen"] = True
        action["freeze_tick"] = int(fr.get("tick", 0) or 0)
        action["freeze_reason"] = str(fr.get("freeze_reason") or "guardian_invariant")

    _write_json(ops / "guardian_action.json", action)

    # Return codes:
    # - 0: hard_ok
    # - 2: hard violations, warn mode
    # - 3: hard violations, freeze applied
    if hard_ok:
        return 0
    if str(mode) == "freeze" and bool(action.get("world_frozen")):
        return 3
    return 2


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--mode", choices=["warn", "freeze"], default="warn")
    ap.add_argument("--out", default="ops/invariant_report.json")
    ns = ap.parse_args(argv)
    return run(workdir=str(ns.workdir), mode=str(ns.mode), out=str(ns.out))


if __name__ == "__main__":
    raise SystemExit(main())
