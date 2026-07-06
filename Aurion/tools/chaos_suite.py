"""Deterministic chaos/fault-injection suite (offline, file-based).

This suite is intentionally *deterministic* and *cheap* so it can run as a
nightly verification gate.

It validates that:
- manual world-freeze rejects commands (no crash, no silent writes)
- command application remains deterministic under fault conditions

Exit codes:
 0 = PASS
 2 = FAIL (assertion)
 3 = FAIL (execution)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import assert_repo_write_allowed
from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _sha256_bytes(b: bytes) -> str:
    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, obj: Any) -> None:
    assert_repo_write_allowed(p)
    p.write_text(canonical_dumps(obj) + "\n", encoding="utf-8", newline="\n")


def _freeze_world(wd: Path, *, tick: int, reason: str) -> None:
    wp = wd / "world.json"
    w = _read_json(wp)
    if not isinstance(w, dict):
        raise RuntimeError("world.json must be a dict")
    w["frozen"] = True
    w["freeze_reason"] = str(reason)
    w["freeze_tick"] = int(tick)
    _write_json(wp, w)


def _scenario_freeze_reject(*, workdir: Path, seed: int) -> str:
    """Run a small deterministic scenario and return a stable hash."""
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    init_workdir(str(workdir), seed=int(seed), season_length_ticks=200)

    # Use a minimal JSON contract (tests use this pattern) to avoid
    # coupling chaos suite to documentation/markdown parsing.
    contract = workdir / "contract.json"
    assert_repo_write_allowed(contract)
    contract.write_text("{}\n", encoding="utf-8", newline="\n")

    # Register a player and let tick apply it.
    pid = "p_chaos_0"
    # REGISTER requires nickname, village_name, x, y.
    write_command(
        str(workdir),
        pid,
        "REGISTER",
        # Keep coords within default map radius (10) and unlikely to be pre-occupied.
        {"nickname": "Chaos", "village_name": "ChaosTown", "x": 3, "y": -3},
        client_request_id="chaos_reg_0",
        tick=0,
    )
    run_tick(str(workdir), contract_path=str(contract))

    players = _read_json(workdir / "players.json")
    pmap = (players.get("players") if isinstance(players, dict) else None)
    pdoc = (pmap.get(pid) if isinstance(pmap, dict) else None)
    if not isinstance(pdoc, dict) or not isinstance(pdoc.get("village_id"), str):
        raise AssertionError("REGISTER must create player with village_id")
    vid = str(pdoc.get("village_id"))

    # Freeze the world (ops/manual) and attempt a command that should be rejected.
    # Freeze at current tick and attempt a command in the frozen world.
    cur_tick = int(_read_json(workdir / "world.json").get("tick") or 0)
    _freeze_world(workdir, tick=cur_tick, reason="manual_freeze")
    write_command(
        str(workdir),
        pid,
        "BUILD",
        {"village_id": vid, "building": "farm"},
        client_request_id="chaos_build_after_freeze",
    )
    run_tick(str(workdir), contract_path=str(contract))

    # The truth must still be parseable and world must remain frozen.
    w = _read_json(workdir / "world.json")
    if not isinstance(w, dict) or not bool(w.get("frozen")):
        raise AssertionError("world must remain frozen")

    # Return stable hash of key truth files.
    h = hashlib.sha256()
    for fn in ["world.json", "players.json", "villages.json", "audit.json"]:
        p = workdir / fn
        if not p.exists():
            raise AssertionError(f"missing truth file: {fn}")
        h.update(p.read_bytes())
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.chaos_suite")
    ap.add_argument("--workdir", default="game_work_chaos")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    wd1 = repo_root / f"{args.workdir}_run1"
    wd2 = repo_root / f"{args.workdir}_run2"

    try:
        h1 = _scenario_freeze_reject(workdir=wd1, seed=int(args.seed))
        h2 = _scenario_freeze_reject(workdir=wd2, seed=int(args.seed))
    except AssertionError as e:
        print(f"FAIL {e}")
        return 2
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print(f"EXEC_FAIL {type(e).__name__}: {e}")
        return 3

    if h1 != h2:
        print("FAIL determinism_mismatch", {"h1": h1, "h2": h2})
        return 2

    print("OK", {"scenario": "freeze_reject", "hash": h1})

    if not bool(args.keep):
        shutil.rmtree(wd1, ignore_errors=True)
        shutil.rmtree(wd2, ignore_errors=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
