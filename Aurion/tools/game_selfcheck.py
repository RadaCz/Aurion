#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""Game self-check (functional smoke, no pytest).

Runs a deterministic end-to-end smoke over:
  - MVP file-based game state (game.mvp)
  - Minimal HTTP API server used by WebUI (clients.game_api.service)

Exit codes:
  0 = OK
  2 = FAILED

Usage:
  AURION.cmd verify                         # canonical (recommended)
  python -m tools.game_selfcheck            # module form
  python tools/game_selfcheck.py            # direct script (repo root on sys.path)

The default workdir lives OUTSIDE the repo root (../_aurion_work_root/game_selfcheck)
because the engine refuses to write game state inside the repo root. Passing a workdir
inside the repo root fails fast unless you also pass --allow-repo-workdir.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _repo_root() -> Path:
    return _REPO_ROOT


def _contract() -> Path:
    return _repo_root() / "game" / "contracts" / "game_contract_v0.json"


def _default_workdir() -> Path:
    """Default game-state workdir, OUTSIDE the repo root (engine refuses repo-root writes)."""
    return _repo_root().parent / "_aurion_work_root" / "game_selfcheck"


def _is_inside_repo_root(p: Path) -> bool:
    try:
        p.resolve().relative_to(_repo_root())
        return True
    except (ValueError, OSError):
        return False


def _ensure_workdir(workdir: Path, seed: int) -> None:
    """Ensure MVP state exists in workdir (init + one registered player, one tick)."""
    from game.mvp.tick_runner import init_workdir, run
    from game.client_writer import write_command
    workdir.mkdir(parents=True, exist_ok=True)
    world = workdir / "world.json"
    if world.exists():
        return
    init_workdir(str(workdir), seed=int(seed), season_length_ticks=1000)
    write_command(str(workdir), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="selfcheck_reg")
    run(str(workdir), contract_path=str(_contract()), ticks=1)


def _run_ticks(workdir: Path, ticks: int) -> None:
    from game.mvp.tick_runner import run
    run(str(workdir), contract_path=str(_contract()), ticks=int(ticks))


def _http_get_json(url: str, timeout: float = 5.0) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        data = resp.read().decode("utf-8")
    return json.loads(data)


def _start_api(workdir: Path, web_root: Path) -> tuple[object, int]:
    # Uses the same tiny in-process server the tests use.
    from clients.game_api.service import _start_test_server
    httpd, port = _start_test_server(str(workdir), web_root=str(web_root), host="127.0.0.1")
    return httpd, int(port)


def run_selfcheck(workdir: Path, ticks: int, seed: int) -> None:
    workdir = workdir.resolve()
    web_root = (_repo_root() / "clients" / "telegram_mini_app" / "static").resolve()

    print(f"[SELFCHK] workdir={workdir}")
    _ensure_workdir(workdir, seed=seed)

    # tick a bit so status isn't empty
    if ticks > 0:
        _run_ticks(workdir, ticks=ticks)

    httpd, port = _start_api(workdir, web_root)
    try:
        base = f"http://127.0.0.1:{port}"

        # Core smoke: the server booted (above) and the player status endpoint serves p1.
        st = _http_get_json(f"{base}/api/game/status?player_id=p1")
        assert isinstance(st, dict) and (st.get("schema") or st.get("village")), "status missing schema/village"

        # Best-effort touches of a few read endpoints (non-fatal: shapes vary by build).
        extra = {}
        for name, ep in (("world_map", "/api/game/world_map?player_id=p1&radius=2"),
                         ("build_cost", "/api/game/build_cost?kind=outpost")):
            try:
                extra[name] = bool(_http_get_json(f"{base}{ep}"))
            except (OSError, ValueError) as _e:
                extra[name] = f"skip:{type(_e).__name__}"

        print(f"[SELFCHK] OK (status served; extra={extra})")
    finally:
        try:
            httpd.shutdown()
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print('[OPS_WARN] tools swallowed exception', str(e))
            pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None,
                    help="Path to game MVP workdir (default: ../_aurion_work_root/game_selfcheck, OUTSIDE the repo)")
    ap.add_argument("--ticks", type=int, default=3, help="How many MVP ticks to run")
    ap.add_argument("--seed", type=int, default=1, help="Seed for init")
    ap.add_argument("--allow-repo-workdir", action="store_true",
                    help="Permit a --workdir inside the repo root (the engine still refuses repo-root writes)")
    args = ap.parse_args(argv)

    workdir = Path(args.workdir) if args.workdir else _default_workdir()
    if _is_inside_repo_root(workdir) and not args.allow_repo_workdir:
        print(
            f"[SELFCHK] FAILED: --workdir is inside the repo root ({workdir.resolve()}).\n"
            f"          The engine refuses to write game state inside the repo. Use an external path, e.g.\n"
            f"          --workdir {_default_workdir()}   (or pass --allow-repo-workdir to override).",
            file=sys.stderr,
        )
        return 2

    try:
        run_selfcheck(workdir, ticks=int(args.ticks), seed=int(args.seed))
        return 0
    except AssertionError as e:
        print(f"[SELFCHK] FAILED (assert): {e}", file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print(f"[SELFCHK] FAILED: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
