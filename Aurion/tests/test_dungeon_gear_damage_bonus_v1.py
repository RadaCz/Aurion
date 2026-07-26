"""D2: equipped hero gear changes dungeon raid combat authoritatively.

Contract (game/content/gear_v1.json affixes.damage_boost.value == 8):
- an equipped damage_boost item multiplies attacker damage by 1080/1000
  (integer milli math) in DUNGEON raids only,
- with no equipped gear the multiplier is exactly 1000 and battle results are
  byte-identical to the pre-gear behavior (no-gear parity),
- unequip restores the exact no-gear outcome,
- the battle report carries the gear contribution (gear_bonus),
- outcomes are deterministic across repeated identical worlds.

Fixture world: seed 1, tier-1 dungeon POI at (6,0), 16 militia — chosen so the
+8% measurably changes defender losses (5 -> 6) while winning either way.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"
POI = (6, 0)
MILITIA = 16


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _tick(wd: Path, n: int = 1) -> None:
    for _ in range(int(n)):
        run_tick(str(wd), contract_path=str(CONTRACT))


def _sword(owner: str = PID) -> dict:
    return {"item_id": "it_sword", "type": "equipment", "key": "sword_uncommon",
            "slot": "weapon", "rarity": "uncommon", "affix": "damage_boost",
            "name": "Tempered Blade", "qty": 1, "owner_id": owner,
            "rng_stats": {"power": 1}}


def _setup(wd: Path) -> str:
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    (wd / "world_config.json").write_text(json.dumps(
        {"schema": "world_config_v1", "dungeon": {"run_enabled": True, "squad_cap": 99}},  # cap opt-out: pin predates P10 cap; subject is gear damage parity
        sort_keys=True) + "\n", encoding="utf-8")
    write_command(str(wd), PID, "REGISTER",
                  {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="reg")
    write_command(str(wd), PID, "HERO_CREATE", {}, client_request_id="hero")
    _tick(wd)
    v = _rj(wd / "villages.json")
    vid = next(k for k, x in v["villages"].items() if x.get("owner_id") == PID)
    v["villages"][vid]["troops"] = {"militia": MILITIA, "archer": 0}
    (wd / "villages.json").write_text(json.dumps(v, indent=2, sort_keys=True) + "\n",
                                      encoding="utf-8")
    (wd / "inventory.json").write_text(json.dumps(
        {"schema": "inventory_v1", "items": [_sword()], "equipped": {}},
        indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(vid)


def _raid(wd: Path, vid: str, tx: str) -> dict:
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI[0], "y": POI[1], "troops": {"militia": MILITIA},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id=tx)
    _tick(wd)
    reps = sorted((wd / "reports").glob("battle_*.json"))
    assert reps, "dungeon raid must write a battle report"
    return _rj(reps[-1])


def _battle_essence(rep: dict) -> tuple:
    return (str(rep.get("winner")),
            json.dumps(rep.get("attacker_losses"), sort_keys=True),
            json.dumps(rep.get("defender_losses"), sort_keys=True))


def test_no_gear_parity_and_equipped_damage_delta_v1(tmp_path: Path) -> None:
    # World N: sword stays in stash. World G: sword equipped before the raid.
    wdN = tmp_path / "n"
    wdN.mkdir()
    vidN = _setup(wdN)
    repN = _raid(wdN, vidN, "raid1")

    wdG = tmp_path / "g"
    wdG.mkdir()
    vidG = _setup(wdG)
    write_command(str(wdG), PID, "EQUIP_GEAR", {"item_id": "it_sword", "slot": "weapon"},
                  client_request_id="eq")
    _tick(wdG)
    repG = _raid(wdG, vidG, "raid1")

    # No-gear report carries an explicit zero contribution.
    assert repN.get("gear_bonus", {}).get("damage_bonus_pct") == 0
    assert repN.get("gear_bonus", {}).get("items") == []

    # Equipped report carries the authoritative contract value and the item.
    gb = repG.get("gear_bonus") or {}
    assert gb.get("damage_bonus_pct") == 8
    assert [i.get("item_id") for i in gb.get("items") or []] == ["it_sword"]

    # The bonus changes the actual battle, measured where it is MONOTONE: the
    # attacker's dealt damage in the replay. Kill counts stopped being monotone
    # on 2026-07-20: under milli resolution + the recalibrated (smaller) rooms
    # this 16-militia scenario saturates (0 attacker losses either way), and
    # more damage can rout the defender EARLIER, leaving fewer dead (measured:
    # 7 -> 6 with +8%). Sparing enemies by beating them faster is coherent
    # game behavior, not a missing bonus — so pin the damage itself.
    assert repG["winner"] == "attacker" and repN["winner"] == "attacker"

    # The SUM over the whole fight is not monotone either — a boosted attacker
    # ends the fight in fewer phases, so the total can drop (measured 66 -> 51
    # while per-phase damage rose). The clean monotone observable is the FIRST
    # attacker strike: identical starting conditions, only the multiplier
    # differs.
    def _first_strike(wd: Path, rep: dict) -> int:
        ref = str(rep.get("replay_ref") or "")
        # B1 relocated replays to replays/<battle_id>.json (route: /api/game/replay/<id>). Read the new
        # location, fall back to the legacy reports/ path.
        rp = wd / "replays" / ref
        if not rp.is_file():
            rp = wd / "reports" / ref
        replay = _rj(rp)
        for ph in (replay.get("phases") or []):
            for e in (ph.get("events") or []):
                if (str(e.get("type") or "") == "damage"
                        and str(e.get("side") or "") == "attacker"):
                    return int(e.get("amount") or 0)
        return 0

    dmgN = _first_strike(wdN, repN)
    dmgG = _first_strike(wdG, repG)
    assert dmgG > dmgN, (
        f"equipped damage_boost must increase the attacker's first strike "
        f"({dmgN} -> {dmgG})"
    )


def test_unequip_restores_exact_no_gear_outcome_v1(tmp_path: Path) -> None:
    # World U: equip then UNEQUIP before the raid -> byte-equal battle essence
    # to the never-equipped world.
    wdN = tmp_path / "n"
    wdN.mkdir()
    vidN = _setup(wdN)
    repN = _raid(wdN, vidN, "raid1")

    wdU = tmp_path / "u"
    wdU.mkdir()
    vidU = _setup(wdU)
    write_command(str(wdU), PID, "EQUIP_GEAR", {"item_id": "it_sword", "slot": "weapon"},
                  client_request_id="eq")
    _tick(wdU)
    write_command(str(wdU), PID, "UNEQUIP_GEAR", {"slot": "weapon"},
                  client_request_id="uneq")
    _tick(wdU)
    repU = _raid(wdU, vidU, "raid1")

    assert _battle_essence(repU) == _battle_essence(repN), \
        "unequip must restore the exact no-gear battle behavior"
    assert repU.get("gear_bonus", {}).get("damage_bonus_pct") == 0


def test_gear_battle_is_deterministic_v1(tmp_path: Path) -> None:
    essences = []
    for sub in ("a", "b"):
        wd = tmp_path / sub
        wd.mkdir()
        vid = _setup(wd)
        write_command(str(wd), PID, "EQUIP_GEAR", {"item_id": "it_sword", "slot": "weapon"},
                      client_request_id="eq")
        _tick(wd)
        essences.append(_battle_essence(_raid(wd, vid, "raid1")))
    assert essences[0] == essences[1], "identical worlds must produce identical gear battles"


def test_failed_raid_still_writes_report_with_gear_line_v1(tmp_path: Path) -> None:
    # Tiny squad loses room 1; the report must still exist and carry gear_bonus.
    wd = tmp_path / "w"
    wd.mkdir()
    vid = _setup(wd)
    v = _rj(wd / "villages.json")
    v["villages"][vid]["troops"] = {"militia": 5, "archer": 0}
    (wd / "villages.json").write_text(json.dumps(v, indent=2, sort_keys=True) + "\n",
                                      encoding="utf-8")
    write_command(str(wd), PID, "EQUIP_GEAR", {"item_id": "it_sword", "slot": "weapon"},
                  client_request_id="eq")
    _tick(wd)
    write_command(str(wd), PID, "DUNGEON_RAID",
                  {"x": POI[0], "y": POI[1], "troops": {"militia": 5},
                   "choice": "hold", "from_village_id": vid},
                  client_request_id="raid_lost")
    _tick(wd)
    reps = sorted((wd / "reports").glob("battle_*.json"))
    assert reps, "FAILED raid must write its battle report"
    rep = _rj(reps[-1])
    assert rep.get("winner") == "defender"
    assert rep.get("gear_bonus", {}).get("damage_bonus_pct") == 8
