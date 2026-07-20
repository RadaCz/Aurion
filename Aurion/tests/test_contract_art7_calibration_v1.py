"""CONTRACT art. 7 — the calibrated first-hour dungeon, pinned end to end.

Calibration 2026-07-20 (P10 step 4), measured on the real milli engine and
bounded from both sides before any number landed:

  spear_t1 2200/2800        strictly beats a militia slot (2000/1000)
  tier-1 rooms (6,2)(7,2)(8,2)   rising; the old formula + template multipliers
                                 double-applied pacing into unbeatable rooms
  hero_xp_per_room_base 100      within-run growth: L1 takes r1, L2 takes r2,
                                 L3 takes the boss — the transplanted hero model
                                 is what carries the run, exactly as designed

Laws pinned here, real content + real formula + real engine, no patches:
  1. 8 bare militia FAIL room 1 — gear decides (article 7's promise);
  2. the honest capped corridor party (3 militia + 5 spear_t1, what the
     tutorial expedition grants) clears ALL THREE rooms in one pass with the
     hero model on;
  3. the clear mints hero gear;
  4. spear_t1 strictly beats militia per slot in content.
"""

from __future__ import annotations

import json
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
CONTRACT = str(REPO / "game" / "contracts" / "game_contract_v0.json")
DUNGEON_XY = (6, 0)  # nearest tier-1 dungeon POI on seed 1


def _world(tmp_path, *, gear: int):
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
    d = cfg.setdefault("dungeon", {})
    d["run_enabled"] = True
    d["hero_model_enabled"] = True  # the played-world profile (serve_and_smoke)
    save("world_config.json", cfg)

    vdoc = load("villages.json")
    vid = next(k for k, v in vdoc["villages"].items()
               if str(v.get("owner_id") or "") == "p1")
    vdoc["villages"][vid]["troops"] = {"militia": 60}
    save("villages.json", vdoc)
    write_command(wd, "p1", "HERO_CREATE", {}, "h1")
    tick()

    idoc = load("items.json")
    fung = idoc.setdefault("players", {}).setdefault("p1", {}).setdefault("fungible", {})
    fung["key/dungeon_t2"] = 1
    if gear:
        fung["unitgear/spear_t1"] = gear
    save("items.json", idoc)
    if gear:
        for i in range(gear):
            write_command(wd, "p1", "EQUIP_VILLAGERS",
                          {"village_id": vid, "unitgear_id": "unitgear/spear_t1",
                           "count": 1}, f"e{i}")
        tick()

    pdoc = load("players.json")
    pdoc["players"]["p1"]["x"], pdoc["players"]["p1"]["y"] = DUNGEON_XY
    save("players.json", pdoc)
    return wd, write_command, tick, load


def _rooms(tmp_path):
    out = []
    log = tmp_path / "events.jsonl"
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            if "DUNGEON_ROOM_COMPLET" in line:
                p = json.loads(line).get("payload") or {}
                out.append((p.get("room"), str(p.get("status") or "")))
    return out


def test_spear_strictly_beats_militia_per_slot_v1() -> None:
    from game.mvp.squad_combat_v1 import load_units_data, unit_battle_stats_milli

    st = unit_battle_stats_milli(load_units_data())
    mil, sp = st["militia"], st["spear_t1"]
    assert sp["atk"] > mil["atk"] and sp["def"] > mil["def"], (
        f"a geared slot must strictly beat a bare one: spear {sp} vs militia {mil}"
    )


def test_calibrated_rooms_are_the_single_authority_v1() -> None:
    from game.mvp.dungeon_raid import create_dungeon_enemy_squad as f

    got = [tuple(f(1, r).values()) for r in (1, 2, 3)]
    assert got == [(6, 2), (7, 2), (8, 2)], (
        f"tier-1 rooms drifted from the calibrated finals: {got} — recalibrate "
        f"against the engine, do not hand-edit"
    )


@pytest.mark.slow_io
def test_bare_party_fails_room_one_v1(tmp_path) -> None:
    wd, write_command, tick, load = _world(tmp_path, gear=0)
    write_command(wd, "p1", "DUNGEON_RAID",
                  {"x": DUNGEON_XY[0], "y": DUNGEON_XY[1],
                   "troops": {"militia": 8}, "choice": "hold"}, "r0")
    tick()
    rooms = _rooms(tmp_path)
    assert rooms and rooms[-1] == (1, "FAILED"), (
        f"CONTRACT FAIL: 8 bare militia must LOSE room 1 (gear is the deciding "
        f"factor); got {rooms}"
    )


@pytest.mark.slow_io
def test_corridor_party_clears_the_run_single_pass_and_mints_gear_v1(tmp_path) -> None:
    wd, write_command, tick, load = _world(tmp_path, gear=5)
    for n in range(4):
        write_command(wd, "p1", "DUNGEON_RAID",
                      {"x": DUNGEON_XY[0], "y": DUNGEON_XY[1],
                       "troops": {"militia": 3}, "choice": "hold"}, f"r{n}")
        tick()
        rooms = _rooms(tmp_path)
        if rooms and rooms[-1][1] == "CLEARED":
            break
    rooms = _rooms(tmp_path)
    assert [s for _, s in rooms] == ["ACTIVE", "ACTIVE", "CLEARED"], (
        f"CONTRACT FAIL: the corridor party (3 militia + 5 spear_t1) must clear "
        f"all three rooms in ONE pass via within-run hero levels; got {rooms}"
    )
    inv = load("inventory.json")
    gear = [i for i in (inv.get("items") or [])
            if isinstance(i, dict) and str(i.get("type") or "") == "equipment"]
    assert gear, "CONTRACT FAIL: the clear must mint hero gear (article 7's payoff)"
    hero = next((h for h in (load("heroes.json").get("items") or [])
                 if h.get("hero_id") == "hero_p1"), {})
    assert int(hero.get("xp") or 0) == 300, (
        f"three tier-1 rooms at base 100 must leave the hero at exactly 300 XP "
        f"(L4); got {hero.get('xp')}"
    )
