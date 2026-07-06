"""Aurion CLI entrypoint (Ops layer).

Subcommands
  replay       Low-level determinism replay proof (tools.determinism_replay)
  replay_proof Phase 2.2 - replay proof wrapper (writes workdir reports)
  npc_only     Phase 2.1 - NPC-only loop + metrics
  npc_metrics  Phase 2.1 - conservative metrics gate for NPC-only
  demo60s      Phase 3.1 - new player in 60s flow
  world_v1     WORLD v1  - two-player world proof (PvP+market+alliance+season)
  world_v1_gate WORLD v1  - world proof + replay + economy invariants
  release_gate Phase 6   - release readiness check (lightweight)
  season_end_v1 Season v1 - export+rewards+freeze (ritual)
  season_trigger_v1 Season v1 - SSOT end-condition evaluator (tick/score)
  season_reset_v1 Season v1 - reset ritual with memory + archive
"""

from __future__ import annotations

import argparse
import sys


def _cmd_replay(argv: list[str]) -> int:
    from tools.determinism_replay import main as replay_main
    return int(replay_main())


def _cmd_replay_proof(argv: list[str]) -> int:
    from tools.phase2_2_replay_proof import main as rp_main
    return int(rp_main(argv))


def _cmd_npc_only(argv: list[str]) -> int:
    from tools.phase2_1_npc_only_loop import main as npc_main
    return int(npc_main())


def _cmd_npc_metrics(argv: list[str]) -> int:
    from tools.phase2_1_metrics_gate import main as gate_main
    return int(gate_main(argv))


def _cmd_demo60s(argv: list[str]) -> int:
    from tools.demo_new_player_60s import main as demo_main
    return int(demo_main())


def _cmd_season_end_v1(argv: list[str]) -> int:
    from tools.season_end_v1 import main as s_main
    return int(s_main(argv))


def _cmd_season_trigger_v1(argv: list[str]) -> int:
    from tools.season_trigger_v1 import main as t_main
    return int(t_main(argv))


def _cmd_season_reset_v1(argv: list[str]) -> int:
    from tools.season_reset_v1 import main as r_main
    return int(r_main(argv))


def _cmd_release_gate(argv: list[str]) -> int:
    from tools.release_gate import main as gate_main
    return int(gate_main())


def _cmd_world_v1(argv: list[str]) -> int:
    from tools.world_v1_run import main as w_main
    return int(w_main())


def _cmd_world_v1_gate(argv: list[str]) -> int:
    from tools.world_v1_gate import main as g_main
    return int(g_main(argv))


def main() -> int:
    ap = argparse.ArgumentParser(prog="aurion")
    sub = ap.add_subparsers(dest="cmd", required=True)

    # We delegate parsing to underlying tools for strictness and compatibility.
    sub.add_parser("replay")
    sub.add_parser("replay_proof")
    sub.add_parser("npc_only")
    sub.add_parser("npc_metrics")
    sub.add_parser("demo60s")
    sub.add_parser("world_v1")
    sub.add_parser("world_v1_gate")
    sub.add_parser("release_gate")
    sub.add_parser("season_end_v1")
    sub.add_parser("season_trigger_v1")
    sub.add_parser("season_reset_v1")

    ns, rest = ap.parse_known_args()

    # Re-inject subcommand into sys.argv so delegated tools see expected args.
    sys.argv = [sys.argv[0]] + rest

    if ns.cmd == "replay":
        return _cmd_replay(rest)
    if ns.cmd == "replay_proof":
        return _cmd_replay_proof(rest)
    if ns.cmd == "npc_only":
        return _cmd_npc_only(rest)
    if ns.cmd == "npc_metrics":
        return _cmd_npc_metrics(rest)
    if ns.cmd == "demo60s":
        return _cmd_demo60s(rest)
    if ns.cmd == "world_v1":
        return _cmd_world_v1(rest)
    if ns.cmd == "world_v1_gate":
        return _cmd_world_v1_gate(rest)
    if ns.cmd == "release_gate":
        return _cmd_release_gate(rest)

    if ns.cmd == "season_end_v1":
        return _cmd_season_end_v1(rest)
    if ns.cmd == "season_trigger_v1":
        return _cmd_season_trigger_v1(rest)
    if ns.cmd == "season_reset_v1":
        return _cmd_season_reset_v1(rest)
    raise SystemExit(2)


if __name__ == "__main__":
    raise SystemExit(main())
