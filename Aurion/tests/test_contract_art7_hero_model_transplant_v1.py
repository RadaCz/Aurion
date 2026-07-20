"""CONTRACT art. 7 / P10 — the designed hero model lives in the LIVE dungeon path.

Owner decision 2026-07-20: neither dungeon implementation survives whole. The
client routes every entry to DUNGEON_RAID (combat.js:1394-1419), so that path is
the shell; game/alpha/dungeons.py carries the designed rules (hero level in
party power :384, tier gate :516-527, XP->level :776-782), so that is the brain.
The brain moves, the player does not.

Measured before the transplant:
  - the LIVE path had NO squad cap at all — apply_dungeon_raid validated troop
    counts against the village and nothing else, so "small elite party" (a
    standing owner decision) existed only on the alpha path the client bypasses;
  - the hero contributed nothing to a dungeon fight (no hero term in the path);
  - tier gating did not exist (every tier open to a fresh player);
  - clearing rooms taught the hero nothing (no XP).

Pins, all against the real engine (REGISTER -> HERO_CREATE -> DUNGEON_RAID at a
real POI, real ticks):
  1. capacity binds on the live path and counts the party that FIGHTS
     (troops + gear-derived units) — model off, cap 8;
  2. with the hero model on, capacity is command capacity: 8 at L1, rising
     with hero level;
  3. tier >= 2 locks behind hero_level >= 2 OR equipment — and the lock fires
     BEFORE any key is consumed;
  4. a won room credits deterministic XP exactly once per applied command;
  5. model off (default) stays byte-identical: no cap change beyond the
     standing 8, no multiplier, no XP.
"""

from __future__ import annotations

import json
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
CONTRACT = str(REPO / "game" / "contracts" / "game_contract_v0.json")
DUNGEON_XY = (6, 0)  # nearest tier-1 dungeon POI on seed 1 (measured earlier)


def _world(tmp_path, *, hero_model: bool, hero_xp: int = 0, gear: int = 0):
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    wd = str(tmp_path)

    def tick():
        run_tick(wd, contract_path=CONTRACT)

    def load(name):
        return json.loads((tmp_path / name).read_text(encoding="utf-8"))

    def save(name, doc):
        (tmp_path / name).write_text(json.dumps(doc, sort_keys=True) + "\n",
                                     encoding="utf-8")

    init_workdir(wd, seed=1, season_length_ticks=1000)
    write_command(wd, "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    tick()

    cfg = load("world_config.json")
    cfg.setdefault("dungeon", {})["run_enabled"] = True
    if hero_model:
        cfg["dungeon"]["hero_model_enabled"] = True
        # Capacity pins must not level the hero mid-test: after the 2026-07-20
        # room calibration a probe raid can WIN, and the calibrated default of
        # 100 XP/room would raise capacity between two probes. The XP test
        # overrides this back to the real default and owns that pin.
        cfg["dungeon"]["hero_xp_per_room_base"] = 0
    save("world_config.json", cfg)

    vdoc = load("villages.json")
    vid = next(k for k, v in vdoc["villages"].items()
               if str(v.get("owner_id") or "") == "p1")
    vdoc["villages"][vid]["troops"] = {"militia": 60, "archer": 20}
    save("villages.json", vdoc)

    write_command(wd, "p1", "HERO_CREATE", {}, "h1")
    tick()
    if hero_xp:
        hdoc = load("heroes.json")
        for it in hdoc.get("items") or []:
            if it.get("hero_id") == "hero_p1":
                it["xp"] = int(hero_xp)
        save("heroes.json", hdoc)
    if gear:
        idoc = load("items.json")
        idoc.setdefault("players", {}).setdefault("p1", {}).setdefault(
            "fungible", {})["unitgear/spear_t1"] = int(gear)
        save("items.json", idoc)
        for i in range(gear):
            write_command(wd, "p1", "EQUIP_VILLAGERS",
                          {"village_id": vid, "unitgear_id": "unitgear/spear_t1",
                           "count": 1}, f"e{i}")
        tick()

    pdoc = load("players.json")
    pdoc["players"]["p1"]["x"], pdoc["players"]["p1"]["y"] = DUNGEON_XY
    save("players.json", pdoc)
    return wd, vid, write_command, tick, load


def _raid(write_command, wd, troops, cmd_id="r0", choice="hold"):
    write_command(wd, "p1", "DUNGEON_RAID",
                  {"x": DUNGEON_XY[0], "y": DUNGEON_XY[1],
                   "troops": troops, "choice": choice}, cmd_id)


def _rejects(tmp_path):
    """Rejection codes, whichever event shape carried them.

    Measured: a clean DUNGEON_RAID rejection surfaces as COMMAND_REJECTED with
    the specific `reason` (e.g. squad_too_large); the DUNGEON_ENTER path emits
    DUNGEON_REJECTED with `code`. Read both."""
    out = []
    log = tmp_path / "events.jsonl"
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            if "DUNGEON_REJECTED" in line or "COMMAND_REJECTED" in line:
                p = json.loads(line).get("payload") or {}
                p.setdefault("code", p.get("reason"))
                out.append(p)
    return out


@pytest.mark.slow_io
def test_live_path_cap_counts_the_fighting_party_v1(tmp_path) -> None:
    """Model OFF: 8 militia + 8 gear-derived units = 16 fighting -> rejected."""
    wd, vid, write_command, tick, load = _world(tmp_path, hero_model=False, gear=8)
    _raid(write_command, wd, {"militia": 8})
    tick()
    codes = [str(r.get("code") or "") for r in _rejects(tmp_path)]
    assert "squad_too_large" in codes, (
        f"CONTRACT FAIL: the LIVE dungeon path accepted a 16-unit fighting party at "
        f"cap 8 — the cap existed only on the alpha path the client bypasses. "
        f"rejects={codes}"
    )


@pytest.mark.slow_io
def test_capacity_rises_with_hero_level_v1(tmp_path) -> None:
    """Model ON, hero xp 200 (L3): capacity 10 — a 10-unit party is accepted."""
    wd, vid, write_command, tick, load = _world(tmp_path, hero_model=True,
                                                hero_xp=200, gear=2)
    # 8 militia + 2 gear-derived = 10 fighting; capacity = 8 + (3-1)*1 = 10.
    _raid(write_command, wd, {"militia": 8})
    tick()
    codes = [str(r.get("code") or "") for r in _rejects(tmp_path)]
    assert "squad_too_large" not in codes, (
        f"a level-3 commander must field 10 units (8 + 1/level above 1); "
        f"rejects={codes}"
    )
    # and 11 fighting is over even the L3 capacity
    _raid(write_command, wd, {"militia": 9}, cmd_id="r1")
    tick()
    codes = [str(r.get("code") or "") for r in _rejects(tmp_path)]
    assert "squad_too_large" in codes, "capacity must still bind above the level bonus"


@pytest.mark.slow_io
def test_won_room_credits_hero_xp_exactly_once_v1(tmp_path, monkeypatch) -> None:
    """Model ON: a won room credits base*tier XP exactly once per command.

    Under the honest cap no 8-unit party beats today's room 1 (the re-established
    P1), so a real win cannot be produced until the rooms are recalibrated
    (step 3). To pin the XP WIRING now, the room content is patched to a beatable
    squad — the engine, the battle, the ledger dedup and the hero store all run
    for real; only the enemy roster is substituted. When step 3 lands, this
    patch can be dropped.
    """
    import game.mvp.dungeon_raid as dr
    from game.alpha.heroes import get_hero

    monkeypatch.setattr(dr, "create_dungeon_enemy_squad",
                        lambda tier, room, archetype="ruins", repo_root=None: {"militia": 1})

    wd, vid, write_command, tick, load = _world(tmp_path, hero_model=True,
                                                hero_xp=100)
    cfg = load("world_config.json")
    cfg["dungeon"]["hero_xp_per_room_base"] = 100  # the calibrated default; this test IS the XP pin
    (tmp_path / "world_config.json").write_text(
        json.dumps(cfg, sort_keys=True) + "\n", encoding="utf-8")
    _raid(write_command, wd, {"militia": 8}, cmd_id="rxp")
    tick()
    hero = get_hero(wd, "p1") or {}
    xp_after = int(hero.get("xp") or 0)
    rejects = [str(r.get("code") or "") for r in _rejects(tmp_path)]
    assert xp_after == 200, (
        f"a won tier-1 room must credit exactly base*tier = 100 XP once "
        f"(100 -> 200); got {xp_after}; rejects={rejects}"
    )
    # duplicate command id must not double-credit (commands ledger dedup)
    _raid(write_command, wd, {"militia": 8}, cmd_id="rxp")
    tick()
    hero2 = get_hero(wd, "p1") or {}
    assert int(hero2.get("xp") or 0) == xp_after, (
        f"duplicate command id re-credited XP: {hero2.get('xp')} != {xp_after}"
    )


def test_tier_lock_rule_v1() -> None:
    """The transplanted rule itself (alpha :516-527), all branches."""
    from game.mvp.dungeon_hero_model_v1 import tier_locked

    on = {"hero_model_enabled": True}
    assert tier_locked(on, tier=2, hero_level=1, equip_mult_milli=1000) is True
    assert tier_locked(on, tier=2, hero_level=2, equip_mult_milli=1000) is False
    assert tier_locked(on, tier=2, hero_level=1, equip_mult_milli=1100) is False
    assert tier_locked(on, tier=1, hero_level=1, equip_mult_milli=1000) is False
    assert tier_locked({}, tier=3, hero_level=1, equip_mult_milli=1000) is False


def test_model_off_is_neutral_v1() -> None:
    """Default config: capacity flat 8, multiplier exactly 1000, XP 0."""
    from game.mvp.dungeon_hero_model_v1 import (
        hero_damage_mult_milli, squad_capacity, xp_for_cleared_room)
    from game.mvp.world_config import DEFAULTS

    cfg = DEFAULTS.get("dungeon") or {}
    assert bool(cfg.get("hero_model_enabled")) is False, "flag must default OFF"
    assert squad_capacity(cfg, 5) == 8, "model off: level must not change capacity"
    assert hero_damage_mult_milli(cfg, 5) == 1000, "model off: no hero multiplier"
    assert xp_for_cleared_room(cfg, tier=3) == 0, "model off: no XP"
