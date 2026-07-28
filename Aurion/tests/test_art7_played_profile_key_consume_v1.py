"""Article-7 play-profile smoke: DUNGEON_RAID consumes a key when played flags are on."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.world_config import load_world_config
from tools.apply_played_world_profile_v1 import apply_played_world_profile, played_profile_flags

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
DUNGEON_XY = (6, 0)  # nearest tier-1 dungeon POI on seed 1


def test_played_profile_dungeon_raid_consumes_key(tmp_path: Path):
    wd = str(tmp_path)
    init_workdir(wd, seed=1, season_length_ticks=1000)
    apply_played_world_profile(tmp_path)
    flags = played_profile_flags(load_world_config(wd))
    assert flags["run_enabled"] is True
    assert flags["require_dungeon_key"] is True
    assert flags["hero_model_enabled"] is True

    def tick():
        run_tick(wd, contract_path=CONTRACT)

    def load(name):
        return json.loads((tmp_path / name).read_text(encoding="utf-8"))

    def save(name, doc):
        (tmp_path / name).write_text(json.dumps(doc, sort_keys=True) + "\n", encoding="utf-8")

    write_command(wd, "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    tick()
    vdoc = load("villages.json")
    vid = next(k for k, v in vdoc["villages"].items()
               if str(v.get("owner_id") or "") == "p1")
    vdoc["villages"][vid]["troops"] = {"militia": 60}
    save("villages.json", vdoc)
    write_command(wd, "p1", "HERO_CREATE", {}, "h1")
    tick()

    idoc = load("items.json")
    fung = idoc.setdefault("players", {}).setdefault("p1", {}).setdefault("fungible", {})
    fung["key/dungeon_t1"] = 1
    save("items.json", idoc)
    k0 = 1

    pdoc = load("players.json")
    pdoc["players"]["p1"]["x"], pdoc["players"]["p1"]["y"] = DUNGEON_XY
    save("players.json", pdoc)

    write_command(
        wd, "p1", "DUNGEON_RAID",
        {"x": DUNGEON_XY[0], "y": DUNGEON_XY[1], "troops": {"militia": 8},
         "choice": "hold", "tactic": "AGGRESSIVE_PUSH"},
        "d1",
    )
    for _ in range(5):
        tick()

    fung_after = load("items.json").get("players", {}).get("p1", {}).get("fungible") or {}
    k1 = int(fung_after.get("key/dungeon_t1") or 0)
    assert k1 < k0, f"key should be consumed on play profile (before={k0} after={k1})"
