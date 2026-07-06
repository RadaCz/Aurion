import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run

def _append_jsonl(p: Path, obj: dict):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, sort_keys=True) + "\n")

def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))

def test_mvp_events_cursor_build_train_attack(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # tick 0: two villages
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c0a","tick":0,"type":"FOUND_VILLAGE","player_id":"p1","payload":{"name":"P1"}})
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c0b","tick":0,"type":"FOUND_VILLAGE","player_id":"p2","payload":{"name":"P2"}})

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    run(str(wd), contract_path=contract, ticks=1)  # process tick 0

    villages = _read(wd/"villages.json")["villages"]
    assert len([vid for vid,v in villages.items() if isinstance(v,dict) and v.get('owner_id')!='npc_0']) == 2
    v1 = next(vid for vid, v in villages.items() if isinstance(v, dict) and v.get('owner_id')=='p1')
    v2 = next(vid for vid, v in villages.items() if isinstance(v, dict) and v.get('owner_id')=='p2')

    # tick 1: build HQ (complete at tick 3) + train militia (complete at tick 3)
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c1a","tick":1,"type":"VILLAGE_BUILD_START","player_id":"p1","payload":{"village_id":v1,"building":"hq"}})
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c1b","tick":1,"type":"TRAIN","player_id":"p1","payload":{"village_id":v1,"unit":"militia","amount":5}})

    run(str(wd), contract_path=contract, ticks=3)  # process ticks 1,2,3

    villages = _read(wd/"villages.json")["villages"]
    assert villages[v1]["buildings"].get("hq", 0) >= 1
    assert villages[v1]["troops"].get("militia", 0) >= 5

    # tick 4: attack (resolve at tick 7 with default travel=3)
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c4a","tick":4,"type":"ATTACK","player_id":"p1","payload":{"from_village_id":v1,"to_village_id":v2,"militia":3}})

    run(str(wd), contract_path=contract, ticks=4)  # ticks 4,5,6,7

    reports = list((wd/"reports").glob("battle_*.json"))
    assert len(reports) >= 1
