"""Expedition XP must accumulate, and hero level must derive from it — one formula.

Bug: game/alpha/expeditions.py SPENT xp in a `while xp >= 10*level` loop and wrote its own
level, while heroes.py (_load) and the dungeon tier-gate DERIVE level = 1 + xp//100 and
overwrite the stored level. A hero at 95 xp claiming an expedition reward "levelled up" in
the completion toast, then read level 1 afterwards with ~100 xp destroyed — so expedition
play actively deleted progress toward the level-2 gate that tier-2 dungeons require. XP now
only accumulates; level is the single derived formula.

Drives the canonical production path (reusing the resolved-rewards harness) with the hero
pre-set to 95 xp — exactly where the old loop would spend it away.
"""

from __future__ import annotations

import json
from pathlib import Path

from tests.test_expedition_resolved_applies_rewards_v1 import (
    _rj,
    _run_tutorial_expedition,
    _setup_world,
    PID,
)


def _hero(wd: Path) -> dict:
    for h in (_rj(wd / "heroes.json").get("items") or []):
        if isinstance(h, dict) and str(h.get("owner_id") or h.get("player_id") or "") in (PID, ""):
            return h
    # fall back to the first hero item
    items = [h for h in (_rj(wd / "heroes.json").get("items") or []) if isinstance(h, dict)]
    assert items, "no hero"
    return items[0]


def test_expedition_xp_accumulates_and_level_is_derived_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup_world(wd)

    # Put the hero mid-progress: at 95 xp the old level-up loop (>= 10*level) would spend the
    # reward straight back out and desync the level from heroes.py's derived formula.
    heroes = _rj(wd / "heroes.json")
    hero0 = [h for h in (heroes.get("items") or []) if isinstance(h, dict)][0]
    hero0["xp"] = 95
    hero0["level"] = 1
    (wd / "heroes.json").write_text(json.dumps(heroes), encoding="utf-8")

    _run_tutorial_expedition(wd, vid)

    hero = _hero(wd)
    xp_after = int(hero.get("xp") or 0)
    level_after = int(hero.get("level") or 1)

    # (1) XP accumulated — the old loop would have driven it BELOW the starting 95.
    assert xp_after > 95, (
        f"expedition xp must accumulate, not be spent by the old level-up loop; xp={xp_after}"
    )
    # (2) Level is the single derived formula (1 + xp//100), consistent with heroes.py + dungeon gate.
    assert level_after == 1 + xp_after // 100, (
        f"hero level must derive from xp (1 + {xp_after}//100 = {1 + xp_after // 100}), got {level_after}"
    )
    # (3) Crossing 100 xp reaches level 2 (the tier-2 dungeon gate), not a phantom high level.
    assert level_after == 2, f"95 xp + a scaled reward must land at level 2, got {level_after}"
