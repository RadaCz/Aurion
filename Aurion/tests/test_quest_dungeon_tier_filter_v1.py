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


def test_progress_reports_fallback_honors_tier_filter_v1(tmp_path) -> None:
    # C4-review pin. Regression from the shipped Phase C1 code:
    # _compute_progress' reports-fallback did not apply the tier filter
    # — so the progress bar could show 1/1 while _eval_complete kept
    # returning False. This flag now exists on both sites; a T2 CLEARED
    # dungeon report must NOT tick a T3 quest's progress.
    from game.mvp.quests_v1 import _compute_progress
    # No stats, no dungeon_runs.json — force the code into the reports
    # fallback path.
    _world_with_stats(tmp_path, {})
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "a.json").write_text(
        json.dumps({"schema": "dungeon_report_v0",
                    "status": "CLEARED",
                    "dungeon_tier": 2,
                    "player_id": "p1"}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    prog = _compute_progress(
        {"type": "DUNGEON_RUN_COMPLETED", "gte": 1, "tier": 3},
        owned=OWNED, npc_tier1_wins=0, market_created=0, market_accepted=0,
        is_alliance_member=False,
        workdir=str(tmp_path), player_id="p1",
    )
    assert prog == {"have": 0, "need": 1}, (
        "reports fallback ticked progress on wrong-tier clear — the bar lies "
        f"to the player: {prog}"
    )
    # And a MATCHING tier still ticks (behaviour still correct without lie).
    prog_ok = _compute_progress(
        {"type": "DUNGEON_RUN_COMPLETED", "gte": 1, "tier": 2},
        owned=OWNED, npc_tier1_wins=0, market_created=0, market_accepted=0,
        is_alliance_member=False,
        workdir=str(tmp_path), player_id="p1",
    )
    assert prog_ok == {"have": 1, "need": 1}, prog_ok


def test_depths_ii_win_three_raids_has_tier_filter_v1() -> None:
    # C4-review pin. The NPC_WINS handler hard-requires tier==1 in the
    # condition (else returns False regardless of raid count) — shipping
    # this quest without a tier field would freeze the entire Depths
    # chapter mid-run.
    import json as _j
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    doc = _j.loads((root / "game" / "content" / "quests" / "depths_chapter_v1.json").read_text(encoding="utf-8"))
    quests = doc["questlines"]["depths_v1"]["quests"]
    row = next(q for q in quests if q.get("id") == "d_depths_ii_win_three_raids")
    cond = row.get("complete_when") or {}
    assert cond.get("type") == "NPC_WINS", cond
    # The engine only credits NPC_WINS when the condition names tier 1.
    # Any other value (or absent) is a shipped-broken quest.
    assert cond.get("tier") == 1, (
        "d_depths_ii_win_three_raids is missing the required tier:1 gate — "
        "engine's NPC_WINS branch (quests_v1.py _eval_complete) returns False "
        "when tier != 1, so the quest can never complete: " + repr(cond)
    )


def test_depths_quests_enrich_with_i18n_keys_v1() -> None:
    # C5-review pin. Before this fix, resolveLabel's regex fallback only
    # matched /^(t2_|q[0-9B]|GUIDE_)/ and would NOT match d_* — so the
    # depths chapter's English title/description/cta shipped straight to
    # the CS player. enrich_quest_item now injects title_key + desc_key
    # + cta.label_key for every shipped depths quest.
    from clients.game_api.ui_labels import enrich_quest_item, DEPTHS_QUEST_COPY_IDS
    for qid in ("d_depths_i_clear_t1", "d_depths_i_craft_gear",
                "d_depths_ii_clear_t2", "d_depths_ii_win_three_raids",
                "d_depths_iii_clear_t3", "d_depths_iii_salvage"):
        item = {"id": qid, "title": "Depths X", "description": "…",
                "cta": {"label": "Go", "action": "tab:map"}}
        out = enrich_quest_item(item)
        assert out.get("title_key") == f"quest.{qid}", (qid, out.get("title_key"))
        assert out.get("desc_key") == f"quest.{qid}.desc", (qid, out.get("desc_key"))
        assert out["cta"].get("label_key") == f"quest.{qid}.cta", (qid, out["cta"].get("label_key"))
    # And the set must match the shipped questline JSON one-for-one, so a
    # future content drop doesn't silently ship an untranslated quest.
    import json as _j
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    doc = _j.loads((root / "game" / "content" / "quests" / "depths_chapter_v1.json").read_text(encoding="utf-8"))
    quest_ids = {q["id"] for q in doc["questlines"]["depths_v1"]["quests"]}
    assert quest_ids == set(DEPTHS_QUEST_COPY_IDS), (
        "DEPTHS_QUEST_COPY_IDS must match depths_chapter_v1.json id set exactly "
        f"(missing: {sorted(quest_ids - set(DEPTHS_QUEST_COPY_IDS))}, extra: "
        f"{sorted(set(DEPTHS_QUEST_COPY_IDS) - quest_ids)})"
    )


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
