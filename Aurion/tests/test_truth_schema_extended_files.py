from __future__ import annotations

import json
from pathlib import Path

from aurion_core.schema_registry import validate_doc
from game.mvp.tick_runner import init_workdir
from game.mvp.alliances import save_alliances
from game.mvp.market import create_offer
from game.alpha import dungeons as dungeons_alpha


def test_truth_schema_extended_files_written_with_schema_version(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # alliances.json
    save_alliances(str(wd), {})
    a = json.loads((wd / "alliances.json").read_text(encoding="utf-8"))
    validate_doc("alliances.json", a)

    # market.json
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
