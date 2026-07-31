"""CONTRACT art. 7 v2 — the calibrated first-hour RPS dungeon, pinned end to end.

Art. 7 v1 (P10 step 4, 2026-07-20) pinned an old raw-stat calibration:
spear_t1 2200/2800 strictly beat a militia slot on both stats, and rooms
were mixed militia/archer sized against that dominance. Phase 2 v3 role-
first stats (2026-07-30) retired raw-stat dominance in favour of matched
budgets + counter tags — spear became a 1200/1800 tank with the
`anti_cav` tag, same combat budget as militia. The v1 rule was superseded.

Art. 7 v2 (Phase 2 v4, 2026-07-31) is the comply-forward: preserve the
ORIGINAL intent ("arming a squad must pay off / bare must fail") on the
NEW mechanism (counter role, not raw stat). The tutorial dungeon teaches
RPS from step one — its defenders are cavalry (via `create_dungeon_enemy_gear`
promotion), which the spear-armed corridor counters and bare militia
does not.

Calibration measured on the real milli engine, both sides bounded:
  spear_t1 1200/1800         role-first tank; anti_cav tag opens counter
  tier-1 rooms (militia anchor + cavalry gear, 8 units/room)
                             r1: 2 militia + 6 light_cav_t1
                             r2: 3 militia + 5 light_cav_t1
                             r3: 4 militia + 4 light_cav_t1
                             cav shrinks; militia grows; counter tension
                             is decisive early, fades toward the boss.
  hero_xp_per_room_base 100  within-run growth: L1 takes r1, L2 r2, L3 r3

Laws pinned here, real content + real formula + real engine, no patches:
  1. 8 bare militia FAIL room 1 — no counter, dies to raw cav (v2 promise);
  2. the honest capped corridor party (3 militia + 5 spear_t1, what the
     tutorial expedition grants) clears ALL THREE rooms in one pass with
     the hero model on — spear's `anti_cav` counter is decisive;
  3. the clear mints hero gear;
  4. spear_t1 is a valid role-first sidegrade of militia at matched budget
     (higher defence for its tank role, `anti_cav` tag opens the matrix).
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


def test_spear_is_a_valid_role_first_sidegrade_of_militia_v1() -> None:
    """Art. 7 v2 (Phase 2 v4 role-first RPS, 2026-07-31): the original
    "strictly beats per-slot" rule from art. 7 v1 was a relic of the flat
    raw-stat era where every geared unit had to dominate a bare militia
    on both axes. Phase 2 v3 role-first stats retired that: units now
    share a matched combat budget (~3000 attack+defense combined) and
    earn their edge through role tags and the counter matrix.

    The invariant art. 7 was really protecting — "arming a squad must
    pay off" — comply-forwards to: a geared unit is a valid sidegrade
    of the bare unit (same budget, different allocation) AND carries a
    tag that opens the counter matrix. Spear satisfies both: budget
    parity with militia, higher defence for its tank role, and the
    `anti_cav` tag that fires in the tier-1 tutorial dungeon (see
    `create_dungeon_enemy_gear`).
    """
    from game.mvp.squad_combat_v1 import load_units_data, unit_battle_stats_milli

    units = load_units_data()
    st = unit_battle_stats_milli(units)
    mil, sp = st["militia"], st["spear_t1"]
    mil_budget = int(mil["atk"]) + int(mil["def"])
    sp_budget = int(sp["atk"]) + int(sp["def"])
    assert sp_budget >= mil_budget, (
        f"role-first budget parity broken: spear {sp_budget} < militia "
        f"{mil_budget} (matched-budget sidegrade must not fall below bare)"
    )
    assert sp["def"] > mil["def"], (
        f"spear must carry its tank role via higher defence than militia: "
        f"spear def={sp['def']} vs militia def={mil['def']}"
    )
    spear_tags = list((units.get("spear_t1") or {}).get("tags") or [])
    assert "anti_cav" in spear_tags, (
        f"spear must carry the anti_cav counter tag (that is its role): tags={spear_tags}"
    )


def test_calibrated_tier1_rps_room_is_the_single_authority_v1() -> None:
    """Art. 7 v2 (Phase 2 v4, 2026-07-31): the tier-1 tutorial dungeon
    teaches RPS from step one. Rooms mix a militia anchor (via `troops`)
    with cavalry defenders (via `create_dungeon_enemy_gear`) so the
    player's `anti_cav` counter is the decisive factor between a bare
    party (no counter → loses to raw cav stats) and a spear-geared
    corridor (counter fires → clears). Cavalry shrinks from r1 to r3
    (6 → 5 → 4) as the militia anchor grows (2 → 3 → 4); total room
    size stays at 8 units.
    """
    from game.mvp.dungeon_raid import (
        create_dungeon_enemy_squad as squad,
        create_dungeon_enemy_gear as gear,
    )

    got_squad = [dict(squad(1, r)) for r in (1, 2, 3)]
    got_gear = [dict(gear(1, r)) for r in (1, 2, 3)]
    assert got_squad == [{"militia": 2}, {"militia": 3}, {"militia": 4}], (
        f"tier-1 tutorial militia anchor drifted: {got_squad} — recalibrate "
        f"against the engine, do not hand-edit"
    )
    assert got_gear == [
        {"unitgear/light_cav_t1": 6},
        {"unitgear/light_cav_t1": 5},
        {"unitgear/light_cav_t1": 4},
    ], (
        f"tier-1 tutorial cavalry (spear counter target) drifted: {got_gear} "
        f"— recalibrate against the engine, do not hand-edit"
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
