"""LOCK (Phase C3, 2026-07-28): progression chips give the player a
one-glance answer to "what ladder am I on" without opening any panel.
Pins:

  1. status_cli emits a `progression` block with dungeon_tier_max=3,
     highest_dungeon_tier_cleared read from world.stats.dungeon_wins_by_tier,
     and hero_xp_in_level/hero_xp_to_next derived from hero.xp.
  2. Absent stats or an empty by-tier map → cleared=0 (no crash).
  3. play.html loads progression_chips_v1.js after the perks panel and
     mounts an anchor pill #progressionChipsPill in the topbar.
  4. coach.js's topbar refresh calls renderProgressionChips() so chips
     stay in sync with every status tick.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _summary(world_stats: dict, hero_xp: int) -> dict:
    from game.mvp.status_cli import _progression_summary
    return _progression_summary(
        {"stats": world_stats},
        {"level": 1 + max(0, hero_xp) // 100, "xp": int(hero_xp)},
    )


def test_progression_reports_highest_tier_cleared_v1() -> None:
    s = _summary({"dungeon_wins_by_tier": {"1": 2, "2": 1}}, 0)
    assert s["highest_dungeon_tier_cleared"] == 2, s
    assert s["dungeon_wins_by_tier"] == {"1": 2, "2": 1}, s
    assert s["dungeon_tier_max"] == 3, s


def test_progression_absent_wins_map_is_zero_v1() -> None:
    s = _summary({}, 0)
    assert s["highest_dungeon_tier_cleared"] == 0, s
    assert s["dungeon_wins_by_tier"] == {}, s


def test_progression_zero_win_counter_ignored_v1() -> None:
    # A tier can appear in the by-tier dict with a 0 counter (e.g. after
    # a run that started tier-3 but wiped) — that must NOT bump
    # highest_tier_cleared to 3.
    s = _summary({"dungeon_wins_by_tier": {"1": 5, "3": 0}}, 0)
    assert s["highest_dungeon_tier_cleared"] == 1, s


def test_progression_hero_xp_progress_v1() -> None:
    # Level derivation is 1 + xp//100; XP-in-level cycles 0..99.
    s0 = _summary({}, 0)
    assert s0["hero_xp_in_level"] == 0 and s0["hero_xp_to_next"] == 100, s0
    s37 = _summary({}, 37)
    assert s37["hero_xp_in_level"] == 37 and s37["hero_xp_to_next"] == 63, s37
    s99 = _summary({}, 99)
    assert s99["hero_xp_in_level"] == 99 and s99["hero_xp_to_next"] == 1, s99
    s100 = _summary({}, 100)
    assert s100["hero_xp_in_level"] == 0 and s100["hero_xp_to_next"] == 100, s100


def test_play_html_loads_progression_chips_and_has_anchor_v1() -> None:
    html = (ROOT / "aurion_web" / "play.html").read_text(encoding="utf-8")
    assert 'js/progression_chips_v1.js' in html, \
        "play.html does not load progression_chips_v1.js"
    assert 'id="progressionChipsPill"' in html, \
        "play.html is missing the #progressionChipsPill anchor in the topbar"
    assert 'data-testid="progression-chips-pill"' in html, \
        "progression-chips-pill testid missing"
    # Anchor sits between tickPill and mePill so the arc reads left→right:
    # coords → tick → arc → player.
    tick_idx = html.index('id="tickPill"')
    chips_idx = html.index('id="progressionChipsPill"')
    me_idx = html.index('id="mePill"')
    assert tick_idx < chips_idx < me_idx, (tick_idx, chips_idx, me_idx)


def test_coach_js_refreshes_chips_on_topbar_tick_v1() -> None:
    coach = (ROOT / "aurion_web" / "js" / "coach.js").read_text(encoding="utf-8")
    assert 'renderProgressionChips' in coach, \
        "coach.js does not call renderProgressionChips — chips would go stale"
