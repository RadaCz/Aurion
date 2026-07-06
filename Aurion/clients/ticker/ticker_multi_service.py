"""Dev multi-session ticker.

Ticks multiple session workdirs stored in AURION_DATA_DIR/sessions.json.
This is DEV-only tooling to simulate multiplayer without running multiple tickers.

Usage:
  python -m clients.ticker.ticker_multi_service --base-dir <AURION_DATA_DIR>

Notes:
- Skips frozen worlds.
- Uses each world's tick_interval_seconds (falls back to 1s).
- Deterministic: no randomness; per-workdir tick is delegated to game.mvp.tick_runner.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import List

from game.mvp.tick_runner import run as run_tick


def _read_json(path: Path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        return default
    return default


def _session_workdirs(base_dir: Path) -> List[Path]:
    reg = _read_json(base_dir / "sessions.json", {})
    items = reg.get("items") if isinstance(reg, dict) else None
    out: List[Path] = []
    if isinstance(items, list):
        for it in items:
            if not isinstance(it, dict):
                continue
            wd = str(it.get("workdir") or "").strip()
            if wd:
                out.append(Path(wd))
    # stable order
    out2 = []
    seen = set()
    for p in sorted(out, key=lambda x: str(x)):
        s = str(p.resolve())
        if s in seen:
            continue
        seen.add(s)
        out2.append(p)
    return out2


def _tick_interval_seconds(workdir: Path) -> int:
    w = _read_json(workdir / "world.json", {})
    try:
        sec = int((w.get("tick_interval_seconds") if isinstance(w, dict) else 0) or 0)
    except (TypeError, ValueError):
        sec = 0
    return max(1, sec) if sec > 0 else 1


def _is_frozen(workdir: Path) -> bool:
    w = _read_json(workdir / "world.json", {})
    try:
        return bool(w.get("frozen")) if isinstance(w, dict) else False
    except (TypeError, ValueError):
        return False


def tick_multi_loop(base_dir: Path) -> int:
    while True:
        wds = _session_workdirs_links(base_dir)
        if not wds:
            # fallback: default workdir
            default_wd = base_dir / "game_work"
            wds = [default_wd]

        # determine sleep based on minimum interval among active (non-frozen) worlds
        intervals = []
        for wd in wds:
            if _is_frozen(wd):
                continue
            intervals.append(_tick_interval_seconds(wd))
        sleep_s = min(intervals) if intervals else 1

        for wd in wds:
            if not wd.exists():
                continue
            if _is_frozen(wd):
                continue
            try:
                # one tick per cycle
                run_tick(workdir=str(wd), ticks=1, strict=False)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print("[OPS_WARN] ticker_multi tick failed", str(wd), str(e))
                continue

        time.sleep(float(sleep_s))


def _session_workdirs_links(base_dir: Path) -> List[Path]:
    # identical to _session_workdirs but also supports sessions/<id>/game_work convention
    out = _session_workdirs(base_dir)
    sdir = base_dir / "sessions"
    if sdir.exists():
        for p in sorted(sdir.glob("*/game_work"), key=lambda x: str(x)):
            out.append(p)
    # unique stable
    uniq = []
    seen = set()
    for p in sorted(out, key=lambda x: str(x)):
        try:
            s = str(p.resolve())
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print("[OPS_WARN] ticker_multi resolve failed", str(p), str(e))
            s = str(p)
        if s in seen:
            continue
        seen.add(s)
        uniq.append(p)
    return uniq


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-dir", default="", help="AURION_DATA_DIR (defaults to env or ~/.aurion/aurion_data_dev)")
    args = ap.parse_args()

    base = str(args.base_dir or "").strip()
    if not base:
        base = str(os.environ.get("AURION_DATA_DIR") or "").strip()
    if not base:
        base = str(Path.home() / ".aurion" / "aurion_data_dev")

    base_dir = Path(base)
    base_dir.mkdir(parents=True, exist_ok=True)

    return tick_multi_loop(base_dir)


if __name__ == "__main__":
    raise SystemExit(main())
