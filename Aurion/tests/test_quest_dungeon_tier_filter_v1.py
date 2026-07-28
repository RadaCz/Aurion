"""LOCK (Phase C, 2026-07-28): DUNGEON_RUN_COMPLETED accepts an optional
{"tier": N} filter used by the Depths chapter (depths_v1) to gate the second
beat on tier-1, tier-2, then tier-3 clears. Pins:

  1. absent tier => any-tier CLEARED counts (behavior of tutorial_vs1 and
     open_beta_v1 must not change);
  2. tier=1 => only tier-1 CLEARED counts, a tier-2 CLEARED does not;
  3. tier=2 => a tier-2 CLEARED counts, a tier-1 CLEARED does not;
  4. tier=3 with no tier-3 CLEARED runs => not complete, even if aggregate
     stats.dungeon_runs_won_total is high (aggregate counters must be
     bypassed when the quest restricts tier — otherwise Depths III would
     complete off a tier-1 clear).
"""

from __future__ import annotations

import json
import pathlib


OWNED = ("v_001", {"buildings": {}, "troops": {}})


def _write_runs(tmp_path: pathlib.Path, runs: dict) -> None:
    (tmp_path / "dungeon_runs.json").write_text(
        json.dumps({"schema": "dungeon_runs_v1", "runs": runs}, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _world_with_stats(tmp_path: pathlib.Path, stats: dict) -> None:
    (tmp_path / "world.json").write_text(
        json.dumps({"schema": "world_v0", "tick": 10, "stats": stats}, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _complete(wd: str, cond: dict) -> bool:
    from game.mvp.quests_v1 import _eval_complete
    return _eval_complete(cond, owned=OWNED, npc_tier1_wins=0, market_created=0,
                          market_accepted=0, is_alliance_member=False,
                          workdir=wd, player_id="p1")


def test_absent_tier_counts_any_cleared_run_v1(tmp_path) -> None:
    _world_with_stats(tmp_path, {})
    _write_runs(tmp_path, {
        "r1": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 2},
    })
    assert _complete(str(tmp_path), {"type": "DUNGEON_RUN_COMPLETED", "gte": 1}) is True


def test_tier1_filter_matches_only_tier1_v1(tmp_path) -> None:
    _world_with_stats(tmp_path, {})
    _write_runs(tmp_path, {
        "r_t2": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 2},
    })
    assert _complete(str(tmp_path),
                     {"type": "DUNGEON_RUN_COMPLETED", "gte": 1, "tier": 1}) is False
    _write_runs(tmp_path, {
        "r_t1": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 1},
        "r_t2": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 2},
    })
    assert _complete(str(tmp_path),
                     {"type": "DUNGEON_RUN_COMPLETED", "gte": 1, "tier": 1}) is True


def test_tier2_filter_matches_only_tier2_v1(tmp_path) -> None:
    _world_with_stats(tmp_path, {})
    _write_runs(tmp_path, {
        "r_t1": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 1},
    })
    assert _complete(str(tmp_path),
                     {"type": "DUNGEON_RUN_COMPLETED", "gte": 1, "tier": 2}) is False


def test_tier3_filter_ignores_aggregate_stats_v1(tmp_path) -> None:
    # Aggregate counter is high (from tier-1/2 clears), but no tier-3 CLEARED
    # run exists — Depths III must not complete off a lower-tier clear.
    _world_with_stats(tmp_path, {
        "dungeon_runs_won_total": 5,
        "dungeon_runs_completed_total": 5,
    })
    _write_runs(tmp_path, {
        "r_t1": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 1},
        "r_t2": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 2},
    })
    assert _complete(str(tmp_path),
                     {"type": "DUNGEON_RUN_COMPLETED", "gte": 1, "tier": 3}) is False
    # Adding a real tier-3 CLEARED flips it.
    _write_runs(tmp_path, {
        "r_t1": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 1},
        "r_t2": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 2},
        "r_t3": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 3},
    })
    assert _complete(str(tmp_path),
                     {"type": "DUNGEON_RUN_COMPLETED", "gte": 1, "tier": 3}) is True


def test_depths_chapter_defs_load_and_have_expected_ids_v1() -> None:
    from game.mvp.quests_v1 import _load_quest_defs
    defs = _load_quest_defs(questline="depths_v1")
    ids = [str(d.get("id") or "") for d in defs]
    # Six-quest crown ambition: T1 clear + gear craft, T2 clear + surface wins,
    # T3 clear + salvage. Pin the exact ordered ids so questline rewrites are
    # deliberate.
    assert ids == [
        "d_depths_i_clear_t1",
        "d_depths_i_craft_gear",
        "d_depths_ii_clear_t2",
        "d_depths_ii_win_three_raids",
        "d_depths_iii_clear_t3",
        "d_depths_iii_salvage",
    ], ids
    # Tier gates must survive as raw ints, not dropped or stringified.
    tiers = {str(d.get("id")): (d.get("complete_when") or {}).get("tier")
             for d in defs if (d.get("complete_when") or {}).get("type") == "DUNGEON_RUN_COMPLETED"}
    assert tiers == {
        "d_depths_i_clear_t1": 1,
        "d_depths_ii_clear_t2": 2,
        "d_depths_iii_clear_t3": 3,
    }, tiers
