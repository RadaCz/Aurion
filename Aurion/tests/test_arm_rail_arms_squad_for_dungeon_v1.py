"""B3 (playtest 2026-07-24): the guided player must reach the first t1 dungeon with a GEARED squad — and
that squad must clear it. REGISTER grants a starter combat kit (bp/unit_spear_t1 + 5 unitgear/spear_t1,
tick_runner.py "enables early dungeon raids via EQUIP_VILLAGERS"), but the arm-villager rail step never
guided the player to EQUIP it: the gear sat as fungible inventory, normalize_stack never saw it, and the
guided player walked into the dungeon with bare militia and silently wiped (the playtest blocker).

Guards:
  (A) the arm rail drives toward a full geared squad — EQUIP when the kit is in hand, FORGE from the
      blueprint when the player holds fewer than the target (e.g. salvaged the kit).
  (B) the resulting rail-built party (3 militia + the equipped spears, fresh L1 commander) clears the
      first tier-1 dungeon in-run — the "feel" guard: a rail-built squad must not silently wipe.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.dungeon_raid import read_dungeon_run
from game.mvp.player_flow_v1 import build_player_flow, _ARM_SQUAD_SPEAR_TARGET


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _arm_status(*, equipped: int, owned: int):
    return {
        "village_id": "v1",
        "village": {"id": "v1", "buildings": {"barracks": 1, "workshop": 1},
                    "resources": {"wood": 600, "clay": 400, "iron": 400, "food": 400},
                    "militia_gear": {"unitgear/spear_t1": equipped}},
        "troops": {"militia": 3},
        "items_fungible": {"unitgear/spear_t1": owned, "bp/unit_spear_t1": 1},
        "quest_rail": {"active_id": "t2_arm_villager", "first_combat_done": True, "label": "Arm Your Squad"},
    }


def _primary(pf):
    return next((a for a in (pf.get("available_actions") or []) if a.get("primary")), None)


def _find_tier1_dungeon(world_seed: str, workdir: str, radius: int = 15):
    from game.world.map_poi_resolver_v1 import PoiResolverContext
    from game.mvp.dungeon_raid import get_tile
    ctx = PoiResolverContext.from_workdir(workdir)
    for y in range(-radius, radius + 1):
        for x in range(-radius, radius + 1):
            tile = get_tile(x, y, world_seed, poi_context=ctx)
            poi = tile.get("poi") if isinstance(tile, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon" and int(poi.get("tier") or 1) == 1:
                return (x, y)
    return None


def test_arm_rail_equips_the_starter_kit():
    # Kit in hand (starter grant: 5 owned, 0 equipped) -> the rail EQUIPS toward the target in one step.
    prim = _primary(build_player_flow(_arm_status(equipped=0, owned=_ARM_SQUAD_SPEAR_TARGET), player_id="p1"))
    assert prim, "arm step must offer a primary CTA when the squad is unarmed"
    pay = prim.get("payload") or {}
    assert str(pay.get("type")) == "EQUIP_VILLAGERS", f"kit in hand -> equip; got {pay.get('type')}"
    assert int((pay.get("payload") or {}).get("count") or 0) == _ARM_SQUAD_SPEAR_TARGET, (
        f"must equip up to the target ({_ARM_SQUAD_SPEAR_TARGET}); got {pay}"
    )


def test_arm_rail_forges_when_the_kit_is_gone():
    # Salvaged the kit (0 owned, 0 equipped) -> the rail FORGES from the blueprint rather than dead-ending.
    prim = _primary(build_player_flow(_arm_status(equipped=0, owned=0), player_id="p1"))
    assert prim, "arm step must still guide when the player holds no gear (forge fallback)"
    assert str((prim.get("payload") or {}).get("type")) == "CRAFT_UNIT_GEAR", (
        f"no gear owned -> forge from the blueprint; got {prim.get('payload')}"
    )


def test_arm_rail_stops_once_the_squad_is_geared():
    # Target reached -> the arm branch no longer forces craft/equip (the rail moves on to the dungeon).
    pf = build_player_flow(_arm_status(equipped=_ARM_SQUAD_SPEAR_TARGET, owned=0), player_id="p1")
    prim = _primary(pf)
    aid = str((prim or {}).get("id", ""))
    assert aid not in ("craft_spear", "equip_villagers"), (
        f"a fully geared squad must not be told to arm again; got {aid}"
    )


def test_rail_built_geared_squad_clears_the_first_dungeon(tmp_path: Path):
    # The "feel" guard: REGISTER's starter kit -> rail equips -> a fresh L1 commander's party clears t1.
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=123, season_length_ticks=1000)
    (wd / "contract.json").write_text(json.dumps({"schema": "contract_v0", "world_seed": "123"}), encoding="utf-8")
    cfg_path = wd / "world_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    if not isinstance(cfg, dict):
        cfg = {}
    cfg.setdefault("schema", "world_config_v1")
    dcfg = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    dcfg["run_enabled"] = True
    # hero_model_enabled is the real played-profile flag (apply_played_world_profile_v1): it activates the
    # commander squad model AND in-run leveling (~100 XP/room, L1->L4) — the mechanism that carries the
    # geared party. Key-gating (require_dungeon_key) is an entry gate, not a combat modifier, so it is
    # omitted here to isolate the combat "feel" guard.
    dcfg["hero_model_enabled"] = True
    cfg["dungeon"] = dcfg
    cfg_path.write_text(json.dumps(cfg, sort_keys=True), encoding="utf-8")
    contract = str(wd / "contract.json")

    def tick(n=1):
        for _ in range(n):
            run_tick(str(wd), contract_path=contract)

    def rj(name):
        return json.loads((wd / name).read_text(encoding="utf-8"))

    def wj(name, doc):
        (wd / name).write_text(json.dumps(doc, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    tick()
    vdoc = rj("villages.json")
    vid = next(k for k, v in vdoc["villages"].items() if v.get("owner_id") == "p1")
    vv = vdoc["villages"][vid]
    # starter kit is granted at REGISTER; confirm it is present (the whole point of the fix)
    owned0 = int(((rj("items.json").get("players") or {}).get("p1") or {}).get("fungible", {}).get("unitgear/spear_t1") or 0)
    assert owned0 >= _ARM_SQUAD_SPEAR_TARGET, f"REGISTER must grant the starter spear kit; owned={owned0}"
    # DUNGEON_RAID sends only 3 militia (the tutorial corridor identity —
    # {militia:3, spear_t1:5} = 8 fight units, exactly the L1 squad_cap). The
    # village stocks a reserve so per-room losses don't self-reject subsequent
    # calls with `not_enough_troops` (test_contract_art7 stocks the same way).
    vv["troops"] = {"militia": 30, "archer": 0}
    vv.setdefault("buildings", {})["barracks"] = 1
    vv["buildings"]["workshop"] = 1
    wj("villages.json", vdoc)
    write_command(str(wd), "p1", "HERO_CREATE", {}, "hero")
    tick()

    def _status():
        _v = rj("villages.json")["villages"][vid]
        return {"village_id": vid, "village": _v, "troops": _v.get("troops"),
                "items_fungible": (((rj("items.json").get("players") or {}).get("p1") or {}).get("fungible") or {}),
                "quest_rail": {"active_id": "t2_arm_villager", "first_combat_done": True, "label": "Arm Your Squad"}}

    def equipped():
        return int((rj("villages.json")["villages"][vid].get("militia_gear") or {}).get("unitgear/spear_t1") or 0)

    for i in range(20):
        if equipped() >= _ARM_SQUAD_SPEAR_TARGET:
            break
        prim = _primary(build_player_flow(_status(), player_id="p1"))
        assert prim, "arm rail must keep offering a primary CTA until the squad is geared"
        pay = prim.get("payload") or {}
        write_command(str(wd), "p1", str(pay.get("type")), pay.get("payload") or {}, f"arm_{i}")
        tick()
    assert equipped() >= _ARM_SQUAD_SPEAR_TARGET, f"the rail failed to arm the squad; equipped={equipped()}"

    coord = _find_tier1_dungeon("123", str(wd))
    assert coord, "no tier-1 dungeon POI within r=15 for seed 123"
    dx, dy = coord
    pdoc = rj("players.json")
    pdoc["players"]["p1"]["x"], pdoc["players"]["p1"]["y"] = dx, dy
    wj("players.json", pdoc)

    status = None
    for room in range(6):
        # Room 1 costs the corridor a militia (spear soaks the counter,
        # infantry eats the bleed); subsequent rooms send whatever militia
        # is still alive so the raid isn't self-rejected with not_enough_troops.
        alive = int((rj("villages.json")["villages"][vid].get("troops") or {}).get("militia") or 0)
        send = min(3, max(0, alive))
        if send <= 0:
            break
        write_command(str(wd), "p1", "DUNGEON_RAID",
                      {"x": dx, "y": dy, "troops": {"militia": send},
                       "choice": "hold"}, f"d{room}")
        tick()
        run = read_dungeon_run(str(wd), "p1", dx, dy)
        status = (run or {}).get("status")
        if status in ("CLEARED", "FAILED"):
            break
    assert status == "CLEARED", (
        f"a rail-built geared squad (3 militia + {_ARM_SQUAD_SPEAR_TARGET} spear, "
        f"fresh L1 commander) must clear the first t1 dungeon in-run; got {status}"
    )
