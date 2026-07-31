"""CONTRACT art. 7 (P9 root) — unit stats have ONE source of truth, one scale.

The scale hole under P9 (PROGRESSION_INTEGRITY.md, 2026-07-20): battle stats came
from two incompatible scales merged in one function:

  - `squad_combat_v1.BASE_UNIT_STATS` (:26-30): hardcoded integers,
    militia 2/1, archer 3/1, scout 1/1 — hp 10/8/6.
  - `game/content/units/units_v1.json`: authored in *milli* against a ~1000
    baseline (spear_t1 attack 900 / defense 1250), converted by
    `(milli + 500) // 1000` -> 1/1.

  `unit_battle_stats` overlaid one onto the other, so a trained, geared unit
  fought with HALF the attack of a bare militia — the P9 inversion.

Reader audit (who consumes unit stats — all verified by import search):
  battle_v1 (all battles incl. dungeon rooms), dungeon_raid snapshot,
  squad_gear_projection_v1 (UI preview), army_mission_v1 (read BASE_UNIT_STATS
  directly), tick_runner squad cap (normalize_stack), raids.py (raw milli
  power/defense — internally consistent, separate consumer), travel_time
  (speed milli), season_v1.

Pin:
  1. militia/archer/scout are DECLARED in units_v1.json (milli, same file as
     every other unit) — content is the single source of truth.
  2. Their effective battle stats are byte-for-byte what they were before the
     unification (2/1 hp10, 3/1 hp8, 1/1 hp6) — this slice moves the source,
     it does not rebalance. Goldens prove the same at world level.
  3. BASE_UNIT_STATS still exists ONLY as the fail-closed fallback for a
     missing/corrupt content file, and matches the content-derived values.
  4. army_mission_v1 computes from the same source as battle.
"""

from __future__ import annotations

import json
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]
UNITS = REPO / "game" / "content" / "units" / "units_v1.json"

# Today's effective battle values — the behavior this slice must NOT change.
# D0.1 (2026-07-29 revert of D1a): attack milli feeds combat directly (not
# power), so T0 archer as a glass-cannon vs militia was atk 3 (3000 milli).
# Phase 2 v4 (2026-07-31, owner brief): archer levelled to the matched
# tier-1 budget of 3000 (2000/1000) — the counter-toggle disconfirming
# probe proved archer's old raw-stat dominance broke the RPS system. This
# guard still holds its original job (unit stats have ONE source of truth,
# battle sees exactly what content authors) — it just tracks the new
# authored numbers rather than the pre-role-first ones.
EXPECTED = {
    "militia": {"hp": 10, "atk": 2, "def": 1},
    "archer": {"hp": 8, "atk": 2, "def": 1},
    "scout": {"hp": 6, "atk": 1, "def": 1},
}


def _units_doc() -> dict:
    return json.loads(UNITS.read_text(encoding="utf-8"))


def test_core_units_are_declared_in_content_v1() -> None:
    """militia/archer/scout must live in units_v1.json like every other unit."""
    units = _units_doc().get("units") or {}
    missing = [u for u in EXPECTED if u not in units]
    assert not missing, (
        f"CONTRACT FAIL: {missing} are not in units_v1.json — their stats live only in "
        f"hardcoded BASE_UNIT_STATS, on a different scale than the content units they "
        f"fight beside. Two scales in one battle is how gear became a downgrade (P9)."
    )
    for uid in EXPECTED:
        bs = (units[uid] or {}).get("base_stats_milli") or {}
        for k in ("attack", "defense", "speed", "power"):
            assert isinstance(bs.get(k), int) and bs[k] > 0, (
                f"{uid}.base_stats_milli.{k} must be a positive int like every other unit"
            )


def test_effective_battle_stats_are_unchanged_v1() -> None:
    """Moving the source must not move a single number."""
    from game.mvp.squad_combat_v1 import load_units_data, unit_battle_stats

    stats = unit_battle_stats(load_units_data())
    for uid, want in EXPECTED.items():
        got = stats.get(uid) or {}
        assert got == want, (
            f"unification changed {uid}'s battle stats: {got} != {want} — this slice "
            f"moves the source of truth, it must not rebalance anything"
        )


def test_fallback_matches_content_v1() -> None:
    """The fail-closed fallback must agree with content, or a missing file would
    silently change combat."""
    from game.mvp.squad_combat_v1 import BASE_UNIT_STATS

    for uid, want in EXPECTED.items():
        assert BASE_UNIT_STATS.get(uid) == want, (
            f"BASE_UNIT_STATS[{uid}] = {BASE_UNIT_STATS.get(uid)} disagrees with the "
            f"content-derived value {want}; fallback and truth must be identical"
        )


def test_army_mission_reads_the_same_source_v1() -> None:
    """army_mission_v1 read BASE_UNIT_STATS directly — its numbers must equal
    what battle derives from content, or the army screen lies about power."""
    from game.mvp.army_mission_v1 import build_army_mission
    from game.mvp.squad_combat_v1 import load_units_data, unit_battle_stats

    stats = unit_battle_stats(load_units_data())
    status = {"troops": {"militia": 5, "archer": 3}}
    mission = build_army_mission(status=status, x=1, y=0, militia=5, archer=3)
    want_atk = 5 * stats["militia"]["atk"] + 3 * stats["archer"]["atk"]
    want_def = 5 * stats["militia"]["def"] + 3 * stats["archer"]["def"]
    sq = mission.get("squad") or {}
    got = (sq.get("attack"), sq.get("defense"))
    assert got == (want_atk, want_def), (
        f"army mission preview {got} disagrees with battle-truth "
        f"({want_atk}/{want_def}) — two readers, two answers"
    )
