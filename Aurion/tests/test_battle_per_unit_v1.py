"""Per-unit battle state in the replay (B2).

The resolver emits, beside the aggregate snapshot, an individual-unit view
(each unit's hp/hp_max/alive) into every replay frame — deterministically,
front ranks falling first — so the renderer can draw each unit's HP.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp.battle_per_unit_v1 import per_unit_detail
from game.mvp.battle_v1 import resolve_battle_v1
from game.mvp.tick_runner import init_workdir


# --- pure module -------------------------------------------------------------

def test_full_pool_all_alive():
    d = per_unit_detail({"militia": 3}, {"militia": 6}, 18, 18)
    assert [x["alive"] for x in d] == [True, True, True]
    assert all(x["hp"] == 6 for x in d)


def test_empty_pool_all_dead():
    d = per_unit_detail({"militia": 3}, {"militia": 6}, 0, 18)
    assert [x["alive"] for x in d] == [False, False, False]
    assert all(x["hp"] == 0 for x in d)


def test_front_falls_first_with_wounded_boundary():
    # 10 of 18 hp left over 3 militia: rear full (6), one wounded (4), front dead (0)
    d = per_unit_detail({"militia": 3}, {"militia": 6}, 10, 18)
    assert [x["hp"] for x in d] == [0, 4, 6]
    assert [x["alive"] for x in d] == [False, True, True]


def test_deterministic():
    a = per_unit_detail({"militia": 4, "archer": 2}, {"militia": 6, "archer": 4}, 20, 32)
    b = per_unit_detail({"militia": 4, "archer": 2}, {"militia": 6, "archer": 4}, 20, 32)
    assert a == b


# --- integration: real replay frames carry per-unit detail -------------------

def _battle(atk_militia, def_militia):
    wd = Path(tempfile.mkdtemp())
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    state = {
        "villages": {"villages": {
            "vA": {"owner_id": "pA", "x": 0, "y": 0, "troops": {"militia": atk_militia}},
            "vB": {"owner_id": "pB", "x": 1, "y": 0, "troops": {"militia": def_militia}},
        }},
        "players": {"players": {"pA": {}, "pB": {}}},
    }
    cmd = {"type": "ATTACK", "player_id": "pA",
           "payload": {"from_village_id": "vA", "to_village_id": "vB", "troops": {"militia": atk_militia}}}
    _res, replay = resolve_battle_v1(state, cmd, {}, workdir=str(wd))
    return replay


def test_replay_frames_carry_per_unit_detail():
    replay = _battle(8, 5)
    phases = replay.get("phases") or []
    assert phases, "expected replay phases"
    for ph in phases:
        snap = ph.get("snapshot_after") or {}
        for side in ("attacker_units_detail", "defender_units_detail"):
            detail = snap.get(side)
            assert isinstance(detail, list) and detail, f"{side} must be a non-empty list"
            for u in detail:
                assert set(u.keys()) >= {"unit", "hp", "hp_max", "alive"}
                assert 0 <= int(u["hp"]) <= int(u["hp_max"])
                assert bool(u["alive"]) == (int(u["hp"]) > 0)


def test_per_unit_attrition_is_monotonic_and_deterministic():
    r1 = _battle(8, 5)
    r2 = _battle(8, 5)
    # deterministic across runs
    assert r1.get("phases") == r2.get("phases")
    # the defender's dead count only grows across frames (units fall, never revive)
    dead_seq = []
    for ph in r1.get("phases") or []:
        detail = (ph.get("snapshot_after") or {}).get("defender_units_detail") or []
        dead_seq.append(sum(1 for u in detail if not u["alive"]))
    assert dead_seq == sorted(dead_seq), f"defender dead count must be monotonic: {dead_seq}"
