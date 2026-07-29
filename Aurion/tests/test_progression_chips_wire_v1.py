"""LOCK (Phase C3, 2026-07-28; C4-hardened): progression chips give the
player a one-glance answer to "what ladder am I on" without opening any
panel. Pins:

  1. status_cli emits a `progression` block with dungeon_tier_max=3,
     highest_dungeon_tier_cleared filtered PER-PLAYER from
     dungeon_runs.json (SSOT), and hero_xp_in_level/hero_xp_to_next
     derived from hero.xp.
  2. Absent dungeon_runs.json or no CLEARED runs → cleared=0 (no crash).
  3. play.html loads progression_chips_v1.js after the perks panel and
     mounts an anchor pill #progressionChipsPill in the topbar.
  4. coach.js's topbar refresh calls renderProgressionChips() so chips
     stay in sync with every status tick.
  5. C4-review pin: another player's CLEARED runs do NOT count toward
     this player's tier ladder (dungeon_wins_by_tier in world.stats is
     world-scoped and would give the wrong answer here).
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _summary(tmp_path: Path, runs: dict | None, hero_xp: int, *, player_id: str = "p1") -> dict:
    from game.mvp.status_cli import _progression_summary
    if runs is not None:
        (tmp_path / "dungeon_runs.json").write_text(
            json.dumps({"schema": "dungeon_runs_v1", "runs": runs}, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return _progression_summary(
        tmp_path, player_id=player_id,
        hero_summary={"level": 1 + max(0, hero_xp) // 100, "xp": int(hero_xp)},
    )


def test_progression_reports_highest_tier_cleared_v1(tmp_path) -> None:
    s = _summary(tmp_path, {
        "r1": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 1},
        "r2": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 1},
        "r3": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 2},
    }, 0)
    assert s["highest_dungeon_tier_cleared"] == 2, s
    assert s["dungeon_wins_by_tier"] == {"1": 2, "2": 1}, s
    assert s["dungeon_tier_max"] == 3, s


def test_progression_absent_runs_file_is_zero_v1(tmp_path) -> None:
    s = _summary(tmp_path, None, 0)
    assert s["highest_dungeon_tier_cleared"] == 0, s
    assert s["dungeon_wins_by_tier"] == {}, s


def test_progression_non_cleared_runs_ignored_v1(tmp_path) -> None:
    # ACTIVE / FAILED runs must NOT bump the tier ladder — otherwise
    # starting a T3 run would flip the chip to 3/3 before the player
    # actually cleared it.
    s = _summary(tmp_path, {
        "r1": {"player_id": "p1", "status": "CLEARED", "dungeon_tier": 1},
        "r2": {"player_id": "p1", "status": "ACTIVE",  "dungeon_tier": 3},
        "r3": {"player_id": "p1", "status": "FAILED",  "dungeon_tier": 3},
    }, 0)
    assert s["highest_dungeon_tier_cleared"] == 1, s


def test_progression_other_players_runs_never_count_v1(tmp_path) -> None:
    # C4-review pin: world.stats.dungeon_wins_by_tier is world-scoped,
    # so if two players share a world their chips would fight; this
    # tests that the derivation is filtered by owner.
    s = _summary(tmp_path, {
        "r_other_t3": {"player_id": "p_other", "status": "CLEARED", "dungeon_tier": 3},
        "r_mine_t1":  {"player_id": "p1",      "status": "CLEARED", "dungeon_tier": 1},
    }, 0, player_id="p1")
    assert s["highest_dungeon_tier_cleared"] == 1, s
    assert s["dungeon_wins_by_tier"] == {"1": 1}, s


def test_progression_hero_xp_progress_v1(tmp_path) -> None:
    # Level derivation is 1 + xp//100; XP-in-level cycles 0..99.
    s0 = _summary(tmp_path, None, 0)
    assert s0["hero_xp_in_level"] == 0 and s0["hero_xp_to_next"] == 100, s0
    s37 = _summary(tmp_path, None, 37)
    assert s37["hero_xp_in_level"] == 37 and s37["hero_xp_to_next"] == 63, s37
    s99 = _summary(tmp_path, None, 99)
    assert s99["hero_xp_in_level"] == 99 and s99["hero_xp_to_next"] == 1, s99
    s100 = _summary(tmp_path, None, 100)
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


def test_progression_chips_have_disambiguating_copy_v1() -> None:
    # Playtester pin (2026-07-29): "Village · Lv N" read as HQ level to a
    # Travian audience but N is a SUM of every building. Reworded to
    # "Village · Σ Lv N"; dungeon chip also gained a "Dungeon · " prefix
    # so "⚔️ 0/3" isn't the only signal.
    en = (ROOT / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (ROOT / "aurion_web" / "i18n" / "cs.js").read_text(encoding="utf-8")
    # Buildings sum must be prefixed with the sum symbol or a word that
    # signals "aggregate", NOT bare "Lv {n}".
    for locale_text, name in ((en, "en.js"), (cs, "cs.js")):
        assert '"progression.buildings":' in locale_text, name
        # Reject the old bare-Lv shape (would read as HQ level).
        import re as _re
        m = _re.search(r'"progression\.buildings":\s*"([^"]+)"', locale_text)
        assert m, name
        assert "Σ" in m.group(1) or "Total" in m.group(1) or "Σ" in m.group(1), (
            name + ": progression.buildings value " + m.group(1) +
            " does not disambiguate a sum from HQ level"
        )
    # Dungeon chip carries a noun (playtester: 0/3 alone is context-free).
    for locale_text, name in ((en, "en.js"), (cs, "cs.js")):
        import re as _re
        m = _re.search(r'"progression\.dungeonTier":\s*"([^"]+)"', locale_text)
        assert m, name
        assert "Dungeon" in m.group(1) or m.group(1).startswith("T{"), (
            name + ": progression.dungeonTier value " + m.group(1) +
            " missing a disambiguating word"
        )
    # Every chip has an accompanying tooltip key so the icon isn't the
    # only semantic signal.
    for k in ("progression.buildings.tooltip", "progression.dungeonTier.tooltip",
              "progression.rarity.tooltip", "progression.heroXp.tooltip"):
        for locale_text, name in ((en, "en.js"), (cs, "cs.js")):
            assert f'"{k}"' in locale_text, f"{name}: missing tooltip key {k}"
