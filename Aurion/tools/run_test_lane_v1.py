"""R16 BLOK A3 — test lane runner (dev / ui-harness / full).

Owner: "TEST TIERING: dev lane (rychlá, minuty) / UI-harness lane
(Chromium, nightly/na vyžádání) / full (před release). Implementuj
markery + runner, zapiš do DEV_MAP."

Usage:
  py -m tools.run_test_lane_v1 dev          # fast, no browser (target < 5 min)
  py -m tools.run_test_lane_v1 ui-harness   # Chromium tests only
  py -m tools.run_test_lane_v1 full         # everything except quarantine
  py -m tools.run_test_lane_v1 quarantine   # ONLY quarantined (nightly diagnostic)

Under the hood: `pytest -m <marker-expr> …`. Markers documented in
`Aurion/pytest.ini` and `Aurion/DEV_MAP.md`.

Behaviour:
  * All lanes SUPPRESS quarantined tests by default (except the explicit
    `quarantine` lane). This encodes the R16 rule "assertions never
    soften; flaky = quarantine, not weakened".
  * `dev` lane excludes `ui_harness` marker (fast: no Chromium).
  * `ui-harness` lane runs `-m ui_harness` (heavy; expect ~15+ min).
  * `full` lane = everything except `quarantine`.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_LANES = {
    "dev": ["-m", "not quarantine and not ui_harness and not longrun and not slow_io"],
    "ui-harness": ["-m", "ui_harness and not quarantine"],
    "full": ["-m", "not quarantine"],
    "quarantine": ["-m", "quarantine"],
}


def run_lane(lane: str, extra: list[str]) -> int:
    if lane not in _LANES:
        print(f"[R16-A3] unknown lane {lane!r}. Available: {list(_LANES.keys())!r}", file=sys.stderr)
        return 2
    args = [sys.executable, "-m", "pytest"] + _LANES[lane] + ["-q"] + extra
    print(f"[R16-A3] running lane {lane}: {' '.join(args)}", flush=True)
    return subprocess.call(args, cwd=str(ROOT))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AURION test lane runner")
    ap.add_argument("lane", choices=list(_LANES.keys()),
                    help="Which lane to run (dev / ui-harness / full / quarantine).")
    ap.add_argument("--", dest="_dash", action="store_true", help="Passthrough marker to pytest.")
    ap.add_argument("extra", nargs="*", help="Passthrough pytest args (e.g. -n auto).")
    args = ap.parse_args(argv)
    return run_lane(args.lane, args.extra or [])


if __name__ == "__main__":
    raise SystemExit(main())
