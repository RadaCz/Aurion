"""REGRESSION (art. 7 corridor, 2026-07-20): DUNGEON_RUN_COMPLETED counted ATTEMPTS.

Measured in a live corridor world: apply_dungeon_raid bumps
`stats.dungeon_runs_total` after EVERY resolved room battle
(dungeon_raid.py:1621 — one bump per raid, win or lose, room or boss), and the
quest reader treated that counter as "runs completed". Clearing ROOM 1 of a
3-room run completed the "Finish a Dungeon Run" quest, the guided rail moved on
to salvage, and the run rotted ACTIVE at room 2 forever — no clear, no gear, no
salvage, corridor dead.

The only stats counter that means "a run was CLEARED" is
`dungeon_runs_won_total` (bumped iff status == CLEARED, dungeon_raid.py:1626).
Pins, on the stored formats verbatim:
  1. one room attempt (runs_total 1, run ACTIVE) does NOT complete the quest;
  2. a CLEARED run does (via dungeon_runs_won_total);
  3. the dungeon_runs.json CLEARED fallback still works when stats are absent.
"""

from __future__ import annotations

import json
import pathlib


COND = {"type": "DUNGEON_RUN_COMPLETED", "gte": 1}
OWNED = ("v_001", {"buildings": {}, "troops": {}})


def _world(tmp_path: pathlib.Path, *, stats: dict, run_status: str | None) -> str:
    (tmp_path / "world.json").write_text(
        json.dumps({"schema": "world_v0", "tick": 10, "stats": stats},
                   sort_keys=True) + "\n", encoding="utf-8")
    if run_status is not None:
        (tmp_path / "dungeon_runs.json").write_text(json.dumps({
            "schema": "dungeon_runs_v1",
            "runs": {"r1": {"player_id": "p1", "x": 6, "y": 0,
                            "status": run_status, "room": 2, "tier": 1}},
        }, sort_keys=True) + "\n", encoding="utf-8")
    return str(tmp_path)


def _complete(wd: str) -> bool:
    from game.mvp.quests_v1 import _eval_complete
    return _eval_complete(COND, owned=OWNED, npc_tier1_wins=0, market_created=0,
                          market_accepted=0, is_alliance_member=False,
                          workdir=wd, player_id="p1")


def test_room_attempt_does_not_complete_the_run_quest_v1(tmp_path) -> None:
    wd = _world(tmp_path, stats={"dungeon_runs_total": 1}, run_status="ACTIVE")
    assert _complete(wd) is False, (
        "one ROOM battle bumped dungeon_runs_total and completed the quest — "
        "attempts are not completions; the run is still ACTIVE at room 2"
    )


def test_cleared_run_completes_via_won_counter_v1(tmp_path) -> None:
    wd = _world(tmp_path,
                stats={"dungeon_runs_total": 3, "dungeon_runs_won_total": 1},
                run_status="CLEARED")
    assert _complete(wd) is True


def test_cleared_run_fallback_without_stats_v1(tmp_path) -> None:
    wd = _world(tmp_path, stats={}, run_status="CLEARED")
    assert _complete(wd) is True
