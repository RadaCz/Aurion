import json
from pathlib import Path
import pytest

from game.mvp.tick_runner import init_workdir, run, GameError

def _append_jsonl(p: Path, obj: dict):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, sort_keys=True) + "\n")

def test_commands_out_of_order_fails(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c0","tick":0,"type":"FOUND_VILLAGE","player_id":"p1","payload":{}})
    run(str(wd), contract_path=contract, ticks=1)  # tick 0 ok

    # out-of-order: tick 0 command appended after we've moved to tick 1
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"late","tick":0,"type":"FOUND_VILLAGE","player_id":"p2","payload":{}})

    with pytest.raises(GameError) as e:
        run(str(wd), contract_path=contract, ticks=1)  # process tick 1, should detect command_in_past
    assert e.value.code == "command_in_past"
