from __future__ import annotations

import json
from pathlib import Path

from aurion_core.schema_registry import validate_doc
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.alliances import save_alliances
from game.mvp.market import create_offer
from game.client_writer import write_command
from game.alpha import dungeons as dungeons_alpha


def test_truth_schema_extended_files_written_with_schema_version(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # alliances.json
    save_alliances(str(wd), {})
    a = json.loads((wd / "alliances.json").read_text(encoding="utf-8"))
    validate_doc("alliances.json", a)

    # market.json -- create_offer needs a real village with a Marketplace
    # (Village Depth Wave 1, 2026-07-12), so register p1 and grant it first.
    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 1, "y": 1}, client_request_id="reg1")
    run_tick(str(wd), contract_path=str(contract_path))
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = next(k for k, v in vdoc["villages"].items() if v.get("owner_id") == "p1")
    vdoc["villages"][vid].setdefault("buildings", {})["market"] = 1
    (wd / "villages.json").write_text(json.dumps(vdoc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    create_offer(str(wd), player_id="p1", give={"wood": 10}, get={"clay": 5})
    m = json.loads((wd / "market.json").read_text(encoding="utf-8"))
    validate_doc("market.json", m)

    # dungeons.json + poi_state.json (alpha dungeon subsystem)
    ddoc = dungeons_alpha._load_dungeons(str(wd))
    dungeons_alpha._save_dungeons(str(wd), ddoc)
    dj = json.loads((wd / "dungeons.json").read_text(encoding="utf-8"))
    validate_doc("dungeons.json", dj)

    ps = dungeons_alpha._load_poi_state(str(wd))
    dungeons_alpha._save_poi_state(str(wd), ps)
    pj = json.loads((wd / "poi_state.json").read_text(encoding="utf-8"))
    validate_doc("poi_state.json", pj)
