from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps
from tools.blackout_test import main as blackout_main
from tools.economy_invariants import check_workdir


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


def run_npc_only_loop(*, workdir: str, ticks: int, seed: int) -> Dict[str, Any]:
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)

    rc = int(
        blackout_main(
            [
                "--profile",
                "smoke",
                "--workdir",
                str(wd),
                "--reset",
                "--bots",
                "0",
                "--ticks",
                str(int(ticks)),
            ]
        )
    )

    metrics_path = wd / "reports" / "blackout_smoke.json"
    metrics = _read_json_dict(metrics_path)
    inv = check_workdir(str(wd))

    out: Dict[str, Any] = {
        "phase": "2.1",
        "kind": "npc_only_loop",
        "workdir": str(wd.resolve()),
        "seed": int(seed),
        "ticks": int(ticks),
        "blackout_rc": int(rc),
        "blackout_report_path": str(metrics_path.resolve()) if metrics_path.exists() else "",
        "blackout": metrics,
        "economy_invariants": inv,
    }

    rep_path = wd / "reports" / "phase2_1_npc_only_loop.json"
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.write_text(canonical_dumps(out) + "\n", encoding="utf-8", newline="\n")
    out["report_path"] = str(rep_path.resolve())

    status = str((metrics.get("status") or "")).lower()
    inv_ok = bool(inv.get("ok"))
    out["ok"] = bool(rc == 0 and inv_ok and status == "ok")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.phase2_1")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--ticks", type=int, default=120)
    ap.add_argument("--seed", type=int, default=1, help="must equal 1 (blackout profile seed)")
    args = ap.parse_args(argv)

    if int(args.seed) != 1:
        raise ValueError("seed must equal 1 for Phase 2.1 (blackout profile seed)")

    res = run_npc_only_loop(workdir=str(args.workdir), ticks=int(args.ticks), seed=int(args.seed))
    print(res)

    return 0 if bool(res.get("ok")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
