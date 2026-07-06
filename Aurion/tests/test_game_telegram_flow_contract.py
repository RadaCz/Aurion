from __future__ import annotations
import pytest

pytestmark = [pytest.mark.contract]

import json
from pathlib import Path

from game.client_writer import write_command, WriterError
from game.mvp.tick_runner import init_workdir

def test_telegram_identity_mapping_docs_present():
    md = Path("docs/game_canon/TELEGRAM_FLOW.md").read_text(encoding="utf-8")
    assert 'player_id = "tg_' in md
    assert 'client_request_id = "tgmsg_' in md

def test_client_writer_wrong_tick_and_write(tmp_path: Path):
    wd = tmp_path/"gw"
    init_workdir(str(wd), seed=1)
    # advance tick to 1 by writing world.json
    world = json.loads((wd/"world.json").read_text(encoding="utf-8"))
    world["tick"] = 1
    (wd/"world.json").write_text(json.dumps(world, sort_keys=True, indent=2), encoding="utf-8")
    # wrong tick
    try:
        write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id":"v1","building":"hq"}, "tgmsg_1_1", tick=0)
        assert False, "expected WriterError"
    except WriterError as e:
        assert e.code == "wrong_tick"
    # ok write
    r = write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, "tgmsg_1_2")
    assert r["status"] == "ok"
    txt = (wd/"commands.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(txt) == 1
    obj = json.loads(txt[0])
    assert obj["player_id"] == "tg_1"
    assert obj["client_request_id"] == "tgmsg_1_2"
    assert obj["tick"] == 1
