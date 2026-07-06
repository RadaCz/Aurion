#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""DAO season buff loop gate — propose (seed) → vote → tally visible."""

from __future__ import annotations

import argparse
import shutil
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from game.mvp.season_buff_vote_v1 import build_season_buff_vote_surface, is_season_buff_proposal
from game.mvp.tick_runner import init_workdir, run_tick, load_state
from game.client_writer import write_command

_SCHEMA = "dao_season_buff_loop_gate_v1"
_PASS = "DAO_SEASON_BUFF_LOOP_PASS"
_FAIL = "DAO_SEASON_BUFF_LOOP_FAIL"
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"


def run_gate(*, workdir: Path) -> dict:
    gwd = workdir / "game_work"
    if gwd.exists():
        shutil.rmtree(gwd)
    gwd.mkdir(parents=True)
    init_workdir(str(gwd), seed=3, season_length_ticks=500)
    run_tick(str(gwd), contract_path=str(CONTRACT))

    world, _, _ = load_state(str(gwd))
    pid = "dao_voter_test"

    surface = build_season_buff_vote_surface(world, player_id=pid, act=2)
    fails: list[str] = []
    surface2: dict = {}
    if not surface.get("visible"):
        fails.append("season_buff_not_visible")
    featured = surface.get("featured") if isinstance(surface.get("featured"), dict) else {}
    prop_id = str(featured.get("proposal_id") or "")
    if not prop_id:
        fails.append("missing_proposal_id")

    gov = world.get("governance") if isinstance(world.get("governance"), dict) else {}
    active = gov.get("active_proposals") if isinstance(gov.get("active_proposals"), list) else []
    if not any(is_season_buff_proposal(p) for p in active if isinstance(p, dict)):
        fails.append("no_season_buff_in_world")

    if prop_id and not fails:
        write_command(
            workdir=str(gwd),
            player_id=pid,
            command_type="DAO_VOTE",
            payload={"proposal_id": prop_id, "vote": "yes"},
            client_request_id="gate_dao_vote_yes",
        )
        run_tick(str(gwd), contract_path=str(CONTRACT))
        world2, _, _ = load_state(str(gwd))
        surface2 = build_season_buff_vote_surface(world2, player_id=pid, act=2)
        f2 = surface2.get("featured") if isinstance(surface2.get("featured"), dict) else {}
        if f2.get("my_vote") != "yes":
            fails.append("vote_not_recorded")
        if int(f2.get("votes_yes") or 0) < 1:
            fails.append("yes_tally_zero")

    ok = not fails
    return {
        "schema": _SCHEMA,
        "ok": ok,
        "verdict": _PASS if ok else _FAIL,
        "failed": fails,
        "proposal_id": prop_id,
        "votes_yes": int((surface2.get("featured") or {}).get("votes_yes") or 0) if prop_id else 0,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--report-dir", default=str(ROOT / "reports" / "dao_season_buff_loop_gate_v1"))
    args = ap.parse_args(argv)
    base = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "dao_season_buff_gate_v1")
    workdir = guard_repo_write((base / f"run_{uuid.uuid4().hex[:8]}").resolve())
    report_dir = guard_repo_write(Path(args.report_dir).resolve())
    report_dir.mkdir(parents=True, exist_ok=True)

    doc = run_gate(workdir=workdir)
    (report_dir / "dao_season_buff_loop_gate.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(canonical_dumps({"schema": f"{_SCHEMA}_result", "ok": doc["ok"], "verdict": doc["verdict"], "failed": doc["failed"]}))
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
