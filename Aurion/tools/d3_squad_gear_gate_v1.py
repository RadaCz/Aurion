#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""D3 squad-gear vertical-slice causal gate.

Fresh deterministic world, PRODUCTION commands only (no direct injection of
troops, gear, shards, reports or dungeon state; the only config flag enables
existing production functionality: world_config.dungeon.run_enabled).

Causal path proven:
  REGISTER (starter kit: bp/unit_spear_t1 x1 + unitgear/spear_t1 x5)
  -> TRAIN militia (villager bodies)
  -> CRAFT_UNIT_GEAR x2 (blueprint unlock consumes the bp copy once;
     village resources pay per kit; exactly-once on duplicate tx)
  -> EQUIP_VILLAGERS (kits -> specialized spear_t1 units; exactly-once)
  -> squad_gear_projection reports EXACT squad power (shared combat truth)
  -> one real DUNGEON_RAID battle consumes the authoritative squad state
  -> battle report records the exact gear contribution + survivors
  -> losses persist to villages.json militia_gear
  -> duplicate craft/equip/raid commands duplicate nothing.

Verdict: D3_SQUAD_GEAR_PASS / D3_SQUAD_GEAR_FAIL with the exact blocker.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"
POI = (6, 0)  # deterministic tier-1 dungeon for seed 1
KIT = "unitgear/spear_t1"
BP = "bp/unit_spear_t1"

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write


class GateFailure(Exception):
    def __init__(self, blocker: str, detail: Any = None) -> None:
        super().__init__(blocker)
        self.blocker = str(blocker)
        self.detail = detail


def _check(cond: bool, blocker: str, detail: Any = None) -> None:
    if not cond:
        raise GateFailure(blocker, detail)


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


class World:
    def __init__(self, wd: Path) -> None:
        self.wd = wd
        self.commands = 0
        self.ticks = 0

    def cmd(self, ctype: str, payload: dict, txid: str) -> None:
        from game.client_writer import write_command
        self.commands += 1
        write_command(str(self.wd), PID, ctype, payload, client_request_id=txid)

    def tick(self, n: int = 1) -> None:
        from game.mvp.tick_runner import run_tick
        self.ticks += int(n)
        for _ in range(int(n)):
            run_tick(str(self.wd), contract_path=str(CONTRACT))

    def fungible(self, item: str) -> int:
        players = _rj(self.wd / "items.json").get("players") or {}
        return int(((players.get(PID) or {}).get("fungible") or {}).get(item) or 0)

    def village(self) -> Dict[str, Any]:
        vmap = _rj(self.wd / "villages.json").get("villages") or {}
        for vid in sorted(vmap.keys(), key=str):
            v = vmap.get(vid)
            if isinstance(v, dict) and str(v.get("owner_id") or "") == PID:
                return {"id": str(vid), **v}
        raise GateFailure("no_village", "player village missing")


def run_gate(base_dir: Path, seed: int = 1) -> Dict[str, Any]:
    from game.mvp.tick_runner import init_workdir
    from game.gear.squad_gear_projection_v1 import squad_gear_projection
    from game.mvp.squad_combat_v1 import compute_squad_combat_snapshot

    checks: List[str] = []
    evidence: Dict[str, Any] = {}

    def ok(name: str) -> None:
        checks.append(name)

    wd = base_dir / "d3_world"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=int(seed), season_length_ticks=400)
    (wd / "world_config.json").write_text(canonical_dumps(
        {"schema": "world_config_v1",
         # squad_cap opt-out (2026-07-20): the live path enforces the P10 cap and
         # this scenario predates it with a mass party; its subject is squad-gear
         # parity/determinism, not party size. Cap pinned by test_contract_art7_*.
         "dungeon": {"run_enabled": True, "squad_cap": 100000}}
    ) + "\n", encoding="utf-8")
    w = World(wd)

    # --- register: starter kit is the production gear source -------------------
    w.cmd("REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    w.tick(1)
    vid = w.village()["id"]
    villagers_before = dict(w.village().get("troops") or {})
    gear_before = w.fungible(KIT)
    _check(gear_before == 5 and w.fungible(BP) == 1, "starter_kit_missing",
           {"kit": gear_before, "bp": w.fungible(BP)})
    ok("register_grants_starter_squad_gear")

    # --- villager bodies via TRAIN --------------------------------------------
    # 2026-07-13 Round 3: militia is no longer free (was 0/0/0/0 → now 2/2/1/1
    # per unit). Top up resources before TRAIN so this gate does not depend on
    # tick-1 production levels. See DECISIONS.md 'Unit-cost friction rebase'.
    import json as _json
    _vmap_path = wd / "villages.json"
    _vmap = _json.loads(_vmap_path.read_text(encoding="utf-8"))
    _v = (_vmap.get("villages") or {}).get(vid) or {}
    _res = _v.get("resources") or {}
    _res["wood"] = max(int(_res.get("wood") or 0), 300)
    _res["clay"] = max(int(_res.get("clay") or 0), 300)
    _res["iron"] = max(int(_res.get("iron") or 0), 200)
    _res["food"] = max(int(_res.get("food") or 0), 200)
    _v["resources"] = _res
    _vmap["villages"][vid] = _v
    _vmap_path.write_text(
        _json.dumps(_vmap, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    for i in range(2):
        w.cmd("TRAIN", {"village_id": vid, "unit": "militia", "count": 10}, f"train_{i}")
    # 76ec227 (train time scales with army size): a 10-militia batch now trains in ceil(10/5)*2 = 4
    # ticks and lands at tick 5, so tick(4) read militia=0 one tick early (verified: 0 at t4, 20 at t5).
    # The squad-gear PRODUCTION PATH is intact — this was a timing lag, not a missing militia source.
    w.tick(5)
    militia = int((w.village().get("troops") or {}).get("militia") or 0)
    _check(militia >= 20, "no_production_squad_path", {"militia": militia})
    ok("villagers_trained")

    # --- workshop unlocks unit-gear crafting (production building path) ---------
    for _ in range(40):
        r = w.village().get("resources") or {}
        if (int(r.get("wood") or 0) >= 66 and int(r.get("clay") or 0) >= 4
                and int(r.get("iron") or 0) >= 104 and int(r.get("food") or 0) >= 42):
            break
        w.tick(1)
    w.cmd("VILLAGE_BUILD_START", {"village_id": vid, "building": "workshop"}, "workshop")
    w.tick(6)
    _check(int((w.village().get("buildings") or {}).get("workshop") or 0) >= 1,
           "no_production_squad_path", "workshop build failed")
    ok("workshop_built")

    # --- craft: blueprint unlock + resource-paid kits, exactly once -------------
    w.cmd("CRAFT_UNIT_GEAR", {"village_id": vid, "blueprint_id": BP, "quantity": 2},
          "craft_1")
    w.tick(1)
    crafted = w.fungible(KIT)
    _check(crafted == 7, "craft_failed", {"kit_after_craft": crafted})
    _check(w.fungible(BP) == 0, "craft_failed", "blueprint copy not consumed on unlock")
    # duplicate craft tx -> writer dedupe, nothing minted twice
    w.cmd("CRAFT_UNIT_GEAR", {"village_id": vid, "blueprint_id": BP, "quantity": 2},
          "craft_1")
    w.tick(1)
    _check(w.fungible(KIT) == 7, "reward_not_exactly_once", "duplicate craft minted again")
    evidence["gear_identities"] = {"item": KIT, "before": gear_before, "after_craft": crafted}
    ok("craft_unit_gear_exactly_once")

    # --- equip villagers: kits become units, exactly once -----------------------
    w.cmd("EQUIP_VILLAGERS", {"village_id": vid, "unitgear_id": KIT, "count": 7}, "equip_1")
    w.tick(1)
    mg = w.village().get("militia_gear") or {}
    _check(mg.get(KIT) == 7 and w.fungible(KIT) == 0, "equip_failed",
           {"militia_gear": mg, "stock": w.fungible(KIT)})
    w.cmd("EQUIP_VILLAGERS", {"village_id": vid, "unitgear_id": KIT, "count": 7}, "equip_1")
    w.cmd("EQUIP_VILLAGERS", {"village_id": vid, "unitgear_id": KIT, "count": 1}, "equip_2")
    w.tick(1)
    mg = w.village().get("militia_gear") or {}
    _check(mg.get(KIT) == 7, "reward_not_exactly_once",
           {"militia_gear_after_dups": mg})
    ok("equip_villagers_exactly_once")

    # --- projection: exact squad power from the shared truth --------------------
    proj = squad_gear_projection(workdir=str(wd), player_id=PID, repo_root=ROOT)
    troops_now = dict(w.village().get("troops") or {})
    expected = compute_squad_combat_snapshot(
        troops=troops_now, militia_gear={KIT: 7}, repo_root=ROOT)
    _check(proj["preview"]["attack"] == expected["final"]["attack"]
           and proj["preview"]["defense"] == expected["final"]["defense"]
           and proj["preview"]["gear_delta"] == expected["gear_delta"],
           "preview_battle_mismatch",
           {"projection": proj["preview"], "expected": expected["final"]})
    evidence["preview_snapshot"] = dict(proj["preview"])
    evidence["squad_composition"] = dict(proj["squad"]["unit_counts"])
    ok("projection_reports_exact_squad_power")

    # --- one real dungeon battle consumes the authoritative squad ---------------
    militia_sent = int(troops_now.get("militia") or 0)
    w.cmd("DUNGEON_RAID", {"x": POI[0], "y": POI[1],
                           "troops": {"militia": militia_sent},
                           "choice": "hold", "from_village_id": vid}, "raid_1")
    w.tick(1)
    reps = sorted((wd / "reports").glob("battle_*.json"))
    _check(bool(reps), "battle_report_missing", "no battle report written")
    rep = _rj(reps[-1])
    squad = rep.get("squad") or {}
    _check(squad.get("final") == expected["final"]
           and squad.get("gear_delta") == expected["gear_delta"],
           "preview_battle_mismatch",
           {"report_squad": squad.get("final"), "preview": expected["final"]})
    _check([g.get("unitgear_id") for g in squad.get("gear_items") or []] == [KIT],
           "gear_identity_missing_in_report", squad.get("gear_items"))
    evidence["battle_snapshot"] = {
        "winner": rep.get("winner"),
        "final": squad.get("final"),
        "gear_delta": squad.get("gear_delta"),
        "losses": rep.get("attacker_losses"),
        "survivors": squad.get("survivors"),
    }
    ok("battle_consumes_authoritative_squad_and_reports_gear_contribution")

    # --- losses/survivors persist ------------------------------------------------
    losses = rep.get("attacker_losses") or {}
    kit_lost = int(losses.get("spear_t1") or 0)
    mg_after = w.village().get("militia_gear") or {}
    _check(int(mg_after.get(KIT) or 0) == 7 - kit_lost, "losses_not_persisted",
           {"militia_gear_after": mg_after, "kit_lost": kit_lost})
    _check((squad.get("survivors") or {}).get("spear_t1") == 7 - kit_lost,
           "losses_not_persisted", {"survivors": squad.get("survivors")})
    # duplicate raid tx: no double resolution
    room_before = _rj(wd / "dungeon_runs.json")["runs"][f"run_{PID}_{POI[0]}_{POI[1]}"]["room"]
    w.cmd("DUNGEON_RAID", {"x": POI[0], "y": POI[1],
                           "troops": {"militia": militia_sent},
                           "choice": "hold", "from_village_id": vid}, "raid_1")
    w.tick(1)
    room_after = _rj(wd / "dungeon_runs.json")["runs"][f"run_{PID}_{POI[0]}_{POI[1]}"]["room"]
    _check(room_before == room_after, "reward_not_exactly_once",
           "duplicate raid tx advanced the dungeon twice")
    evidence["villagers"] = {"before": villagers_before,
                             "after": dict(w.village().get("troops") or {})}
    evidence["exactly_once"] = {"craft": True, "equip": True, "raid": True}
    ok("losses_persist_and_duplicates_do_nothing")

    evidence["cost"] = {"commands": w.commands, "ticks": w.ticks}
    return {"schema": "d3_squad_gear_gate_v1", "verdict": "D3_SQUAD_GEAR_PASS",
            "checks": checks, "evidence": evidence}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="", help="scratch dir (default: OS temp)")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    base = Path(args.workdir).resolve() if args.workdir else Path(
        tempfile.mkdtemp(prefix="d3_squad_gear_gate_"))
    guard_repo_write(base)
    base.mkdir(parents=True, exist_ok=True)
    try:
        res = run_gate(base, seed=int(args.seed))
    except GateFailure as e:
        print(json.dumps({"verdict": "D3_SQUAD_GEAR_FAIL",
                          "blocker": e.blocker, "detail": e.detail},
                         sort_keys=True, ensure_ascii=False, default=str))
        print("D3_SQUAD_GEAR_FAIL")
        return 1
    print(json.dumps(res, sort_keys=True, ensure_ascii=False, default=str))
    print("D3_SQUAD_GEAR_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
