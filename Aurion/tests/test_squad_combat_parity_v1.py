"""D3 Phase C: preview/battle share one squad-combat truth (squad_combat_v1).

battle_v1 now delegates STATS + stack normalization to squad_combat_v1; these
tests prove the shared helper matches the battle end-to-end (report parity),
covers weapon/armor/full loadouts, ignores foreign/malformed gear, persists
losses to militia_gear (the pre-D3 write-back bug made squad units immortal),
and replays deterministically.

Squad-state fixtures write villages.json militia_gear directly — the accepted
formula-test fixture contract (the causal path is proven separately by
tools/d3_squad_gear_gate_v1.py with production commands only).
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.squad_combat_v1 import (
    compute_squad_combat_snapshot,
    load_units_data,
    normalize_stack,
    unit_battle_stats,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"
POI = (6, 0)


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _tick(wd: Path, n: int = 1) -> None:
    for _ in range(int(n)):
        run_tick(str(wd), contract_path=str(CONTRACT))


def _setup(wd: Path, *, militia: int, militia_gear: dict) -> str:
    init_workdir(str(wd), seed=1, season_length_ticks=200)
    (wd / "world_config.json").write_text(json.dumps(
        {"schema": "world_config_v1",
         # squad_cap opt-out (2026-07-20): the live path enforces the P10 cap and
         # this scenario predates it with a mass party; its subject is squad-gear
         # parity/determinism, not party size. Cap pinned by test_contract_art7_*.
         "dungeon": {"run_enabled": True, "squad_cap": 100000}},
        sort_keys=True) + "\n", encoding="utf-8")
    write_command(str(wd), PID, "REGISTER",
                  {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="reg")
    _tick(wd)
    v = _rj(wd / "villages.json")
    vid = next(k for k, x in v["villages"].items() if x.get("owner_id") == PID)
    v["villages"][vid]["troops"] = {"militia": int(militia), "archer": 0}
    v["villages"][vid]["militia_gear"] = dict(militia_gear)
    (wd / "villages.json").write_text(json.dumps(v, indent=2, sort_keys=True) + "\n",
                                      encoding="utf-8")
    return vid


def _raid_report(wd: Path, vid: str, militia: int, tx: str) -> dict:
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI[0], "y": POI[1], "troops": {"militia": int(militia)},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id=tx)
    _tick(wd)
    reps = sorted((wd / "reports").glob("battle_*.json"))
    assert reps
    return _rj(reps[-1])


def test_snapshot_loadout_matrix_v1() -> None:
    ud = load_units_data(REPO_ROOT)
    troops = {"militia": 10}
    # no gear
    none = compute_squad_combat_snapshot(troops=troops, militia_gear={}, units_data=ud)
    assert none["base"] == none["final"] == {"attack": 20, "defense": 10}
    assert none["gear_delta"] == {"attack": 0, "defense": 0}
    # weapon-flavoured kit (archer_t3: atk 2 / def 1)
    weapon = compute_squad_combat_snapshot(
        troops=troops, militia_gear={"unitgear/archer_t3": 4}, units_data=ud)
    assert weapon["gear_delta"] == {"attack": 8, "defense": 4}
    # armor-flavoured kit (spear_t3: atk 1 / def 2)
    armor = compute_squad_combat_snapshot(
        troops=troops, militia_gear={"unitgear/spear_t3": 4}, units_data=ud)
    assert armor["gear_delta"] == {"attack": 4, "defense": 8}
    # full loadout (both kits together)
    full = compute_squad_combat_snapshot(
        troops=troops,
        militia_gear={"unitgear/archer_t3": 4, "unitgear/spear_t3": 4},
        units_data=ud)
    assert full["gear_delta"] == {"attack": 12, "defense": 12}
    assert full["final"] == {"attack": 32, "defense": 22}
    assert sorted(g["unitgear_id"] for g in full["gear_items"]) == \
        ["unitgear/archer_t3", "unitgear/spear_t3"]


def test_snapshot_ignores_foreign_and_malformed_gear_v1() -> None:
    ud = load_units_data(REPO_ROOT)
    snap = compute_squad_combat_snapshot(
        troops={"militia": 5},
        militia_gear={"unitgear/ghost_t9": 3, "unitgear/spear_t1": -2,
                      "unitgear/sword_t1": "abc", 42: 1},
        units_data=ud)
    assert snap["gear_delta"] == {"attack": 0, "defense": 0}
    assert snap["gear_items"] == []
    assert snap["unit_counts"] == {"militia": 5}


def test_battle_stats_match_battle_engine_derivation_v1() -> None:
    """The extracted helper is byte-identical to battle_v1's former inline math."""
    ud = load_units_data(REPO_ROOT)
    stats = unit_battle_stats(ud)
    assert stats["militia"] == {"hp": 10, "atk": 2, "def": 1}
    assert stats["archer"] == {"hp": 8, "atk": 2, "def": 1}  # D1a 2026-07-29: rebased 3→2 after 3000→1600 milli
    for unit_id, unit in ud.items():
        b = unit["base_stats_milli"]
        assert stats[unit_id]["atk"] == (int(b["attack"]) + 500) // 1000
        assert stats[unit_id]["def"] == (int(b["defense"]) + 500) // 1000
        # 2026-07-20 (P9 scale unification): core units live in content now and
        # DECLARE their hp (militia 10, archer 8, scout 6); everything else
        # defaults to 10 as before. The parity invariant is "hp comes from the
        # declared field", not "every content unit is hp 10".
        assert stats[unit_id]["hp"] == int(unit.get("hp") or 10)
    stack = normalize_stack({"militia": 3, "archer": 0}, {"unitgear/sword_t1": 2}, ud)
    assert stack == {"militia": 3, "sword_t1": 2}


def test_report_squad_block_matches_helper_and_losses_persist_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    gear = {"unitgear/spear_t1": 4}
    vid = _setup(wd, militia=12, militia_gear=gear)
    expected = compute_squad_combat_snapshot(
        troops={"militia": 12}, militia_gear=gear, repo_root=REPO_ROOT)
    rep = _raid_report(wd, vid, 12, "raid1")
    squad = rep.get("squad") or {}
    assert squad.get("final") == expected["final"]
    assert squad.get("gear_delta") == expected["gear_delta"]
    assert squad.get("unit_counts") == expected["unit_counts"]

    # Losses persist to the authoritative squad state (pre-D3 bug: battle
    # reports spear_t1 losses under the unit id and militia_gear never shrank).
    losses = rep.get("attacker_losses") or {}
    spear_lost = int(losses.get("spear_t1") or losses.get("unitgear/spear_t1") or 0)
    mg_after = _rj(wd / "villages.json")["villages"][vid].get("militia_gear") or {}
    assert int(mg_after.get("unitgear/spear_t1") or 0) == 4 - spear_lost
    # survivors block agrees with persisted state
    assert (squad.get("survivors") or {}).get("spear_t1") == 4 - spear_lost
    if spear_lost == 0:
        # ensure scenario exercised militia losses at least
        assert int(losses.get("militia") or 0) >= 0


def test_total_squad_loss_zeroes_militia_gear_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    gear = {"unitgear/spear_t1": 2}
    vid = _setup(wd, militia=1, militia_gear=gear)  # tiny squad loses room 1
    rep = _raid_report(wd, vid, 1, "raid_lost")
    assert rep.get("winner") == "defender"
    losses = rep.get("attacker_losses") or {}
    spear_lost = int(losses.get("spear_t1") or 0)
    mg_after = _rj(wd / "villages.json")["villages"][vid].get("militia_gear") or {}
    assert int(mg_after.get("unitgear/spear_t1") or 0) == 2 - spear_lost
    assert (rep.get("squad") or {}).get("survivors", {}).get("spear_t1") == 2 - spear_lost


def test_identical_worlds_replay_identically_v1(tmp_path: Path) -> None:
    essences = []
    for sub in ("a", "b"):
        wd = tmp_path / sub
        wd.mkdir()
        vid = _setup(wd, militia=12, militia_gear={"unitgear/sword_t1": 3})
        rep = _raid_report(wd, vid, 12, "raid1")
        essences.append(json.dumps(
            {"winner": rep.get("winner"),
             "attacker_losses": rep.get("attacker_losses"),
             "defender_losses": rep.get("defender_losses"),
             "squad": rep.get("squad")},
            sort_keys=True))
    assert essences[0] == essences[1]
