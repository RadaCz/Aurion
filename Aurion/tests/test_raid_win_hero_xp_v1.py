"""Every raid win grants the commander +5 XP (owner-approved, 2026-07-12).

Authority map (read before writing this): loot_percent lives in
battle_v1.resolve_battle_v1 (hardcoded default, no ruleset ever sets
"loot_percent"/"max_loot_percent" -- confirmed by grep across
game/config/world_profiles + rulesets.py). Hero XP on raid win does NOT
exist as a generic mechanism -- the only precedent is
first_blood_reward_v1.py, which is feature-flag-gated
(AURION_FIRST_BLOOD_REWARD / world params) and fires exactly once per
player's first NPC win, called from npc_loop.apply_npc_reward_if_needed's
two call sites (fresh-apply + deduped-replay paths).

The frontend already promises this: army.js heroProgressHintHtml() shows
"Next: win a raid to earn commander XP" ONLY while hero.xp is falsy, and
switches to the XP-progress hint the moment hero.xp > 0 -- so wiring
heroes.json's hero.xp is the entire UI surface; no new UI is built here.

This module is deliberately NOT flag-gated (first_blood already covers
the "big one-time bonus" case; this is the small always-on per-win drip
the copy promises) and mirrors first_blood's idempotent-by-report-id +
heroes.json-mutation pattern exactly, tracked in its own dict so the two
mechanisms never collide.
"""

from __future__ import annotations

import json

import pytest

from game.mvp.raid_win_hero_xp_v1 import apply_raid_win_hero_xp_if_needed

pytestmark = [pytest.mark.product]


def _rep(**over):
    base = {
        "schema": "battle_report_v1",
        "winner": "ATTACKER",
        "to": "npc_village_0",
        "attacker_id": "p1",
        "event_id": "e1",
        "tick": 5,
    }
    base.update(over)
    return base


def test_no_grant_when_defender_wins(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    rep = _rep(winner="DEFENDER")
    out = apply_raid_win_hero_xp_if_needed(str(wd), dict(rep))
    assert "hero_xp_gain" not in out


def test_win_grants_flat_five_xp_to_hero(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    (wd / "heroes.json").write_text(
        json.dumps({"schema": "heroes_v1", "items": [
            {"hero_id": "hero_p1", "owner_id": "p1", "xp": 0, "level": 1}]}),
        encoding="utf-8")
    rep = _rep()
    out = apply_raid_win_hero_xp_if_needed(str(wd), dict(rep))
    assert out.get("hero_xp_gain") == 5
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    assert heroes["items"][0]["xp"] == 5


def test_grant_is_idempotent_by_report_id(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    (wd / "heroes.json").write_text(
        json.dumps({"schema": "heroes_v1", "items": [
            {"hero_id": "hero_p1", "owner_id": "p1", "xp": 0, "level": 1}]}),
        encoding="utf-8")
    rep = _rep()
    apply_raid_win_hero_xp_if_needed(str(wd), dict(rep))
    apply_raid_win_hero_xp_if_needed(str(wd), dict(rep))
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    assert heroes["items"][0]["xp"] == 5, "same report id must not grant twice"


def test_second_distinct_win_grants_again(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    (wd / "heroes.json").write_text(
        json.dumps({"schema": "heroes_v1", "items": [
            {"hero_id": "hero_p1", "owner_id": "p1", "xp": 0, "level": 1}]}),
        encoding="utf-8")
    apply_raid_win_hero_xp_if_needed(str(wd), dict(_rep(event_id="e1")))
    apply_raid_win_hero_xp_if_needed(str(wd), dict(_rep(event_id="e2")))
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    assert heroes["items"][0]["xp"] == 10


def test_no_hero_registered_stashes_pending_xp_without_crashing(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    rep = _rep()
    out = apply_raid_win_hero_xp_if_needed(str(wd), dict(rep))
    assert out.get("hero_xp_gain") == 5
    stats = json.loads((wd / "player_stats.json").read_text(encoding="utf-8"))
    assert stats["players"]["p1"]["pending_hero_xp"] == 5


def test_non_battle_report_is_untouched(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    out = apply_raid_win_hero_xp_if_needed(str(wd), {"schema": "something_else"})
    assert "hero_xp_gain" not in out
