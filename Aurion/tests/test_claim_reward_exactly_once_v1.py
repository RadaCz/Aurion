"""CLAIM_REWARD must be exactly-once even when two claim commands for the
SAME quest are queued before either is processed (a real race window).

Found live: clients/game_api/service.py's /api/game/quests/claim route
checks `qrow.get("claimed") is True` by re-reading compute_player_quests()
BEFORE queuing a CLAIM_REWARD command — but claimed_quests only updates
once a tick actually processes the command. Two rapid claim requests for
the same quest (e.g. a double-click, or a scripted duplicate) both read
"not yet claimed" and both queue CLAIM_REWARD before either tick-processes.

game/mvp/tick_runner.py's CLAIM_REWARD handler guards correctly at the
point that matters — `if quest_id in claimed: return {"idempotent": True}`
— checked and updated in-memory before any reward is applied, so
sequential tick processing of two queued commands for the same quest_id
credits the reward exactly once. This test locks that specific scenario
(two commands queued in the same tick, for a t2_ questline quest, which
goes through the "declared reward from quest definition" branch — not just
the older hardcoded q1_/q2_/... ids some other tests cover).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _village_for(villages_doc: dict, pid: str) -> tuple[str, dict]:
    # villages.json also holds NPC villages (e.g. "npc_village_0"), which
    # iterate first in insertion order — picking the dict's first key
    # instead of filtering by owner_id silently reads the wrong village.
    for vid, vv in villages_doc.items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid:
            return vid, vv
    raise KeyError(pid)


def _register_and_tick(wd: Path) -> None:
    init_workdir(str(wd), seed=1, season_length_ticks=300)
    write_command(str(wd), PID, "REGISTER",
                  {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="reg")
    run_tick(str(wd), contract_path=str(CONTRACT))


def _run_scenario(tmp_path: Path, name: str, claim_count: int) -> int:
    """Register a player, optionally queue N same-quest claims, run one more
    tick, and return the food delta across that tick."""
    wd = tmp_path / name
    wd.mkdir()
    _register_and_tick(wd)

    villages_before = _rj(wd / "villages.json")["villages"]
    _, vv_before = _village_for(villages_before, PID)
    food_before = int(vv_before["resources"].get("food") or 0)

    for i in range(claim_count):
        write_command(str(wd), PID, "CLAIM_REWARD", {"quest_id": "t2_found_village"},
                      client_request_id=f"claim{i}")
    run_tick(str(wd), contract_path=str(CONTRACT))

    villages_after = _rj(wd / "villages.json")["villages"]
    _, vv_after = _village_for(villages_after, PID)
    food_after = int(vv_after["resources"].get("food") or 0)
    return food_after - food_before


def test_double_claim_command_credits_reward_exactly_once(tmp_path):
    # Isolate the reward from ordinary per-tick production noise: a control
    # scenario with zero claims measures pure production delta for that
    # tick; the reward's contribution is whatever the claim scenarios add
    # on top of that same baseline (same seed, same tick => same production).
    control_delta = _run_scenario(tmp_path, "control", claim_count=0)

    # Two claims for the SAME quest, queued back-to-back before any tick
    # processes either — replicates the real race window found live.
    double_claim_delta = _run_scenario(tmp_path, "double_claim", claim_count=2)

    wd = tmp_path / "double_claim"
    players = _rj(wd / "players.json")["players"][PID]
    claimed = players.get("claimed_quests") or []

    # Reward (+50 food per tutorial_v2 questline) applied exactly once, not
    # twice (+100 on top of production would mean the race let it
    # double-credit).
    reward_delta = double_claim_delta - control_delta
    assert reward_delta == 50, (
        f"expected exactly one +50 food reward on top of production, got "
        f"reward_delta={reward_delta} (control={control_delta}, "
        f"double_claim={double_claim_delta})"
    )
    assert claimed.count("t2_found_village") == 1
