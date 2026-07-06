"""E2E-ish smoke for Vertical Slice VS1.

This is a deterministic, dependency-free check that the *game loop* works:
  - init workdir
  - enable VS1
  - run the built-in demo flow (register -> build -> train -> attack -> report)

This does not require starting the HTTP API server.
It validates that core game mechanics and reports are produced.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.ensure_workdir import ensure_workdir
from tools.enable_vertical_slice_v1 import enable_vs1
from tools.demo_flow import run_demo


def smoke(workdir: str) -> dict:
    # Fresh world if missing. If a world already exists, we do NOT overwrite it.
    # For smoke, it is recommended to pass a dedicated empty folder.
    ensure_workdir(workdir, seed=1, season_length_ticks=30)
    enable_vs1(workdir)

    # The demo flow initializes the world; if the world already exists,
    # we keep it and only require that the demo ends with at least one battle report.
    # To avoid overwriting an existing world, run_demo() expects a fresh workdir.
    # If world.json already exists, we run a minimal proof check.
    wd = Path(workdir)
    if (wd / "world.json").exists() and (wd / "players.json").exists() and (wd / "villages.json").exists() and (wd / "commands.jsonl").exists() and (wd / "events.jsonl").exists():
        # If already initialized, still attempt demo if no reports exist.
        if not sorted((wd / "reports").glob("battle_*.json"), key=lambda p: p.as_posix()):
            try:
                res = run_demo(workdir)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                return {"ok": False, "error": "demo_failed", "detail": str(e)}
        # Validate at least one battle report exists.
        reports = sorted([p.name for p in (wd / "reports").glob("battle_*.json")])
        return {"ok": bool(reports), "reports": reports, "workdir": str(wd)}
    try:
        res = run_demo(workdir)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] tools swallowed exception', str(e))
        return {"ok": False, "error": "demo_failed", "detail": str(e)}
    # Validate report files exist.
    reports = sorted([p.name for p in (Path(workdir) / "reports").glob("battle_*.json")])
    return {"ok": bool(reports), "reports": reports, "workdir": str(Path(workdir).resolve()), "demo": res}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.smoke_vs1")
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args(argv)
    out = smoke(args.workdir)
    print(json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False))
    return 0 if out.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
