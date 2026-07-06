import json
from pathlib import Path
from game.mvp.tick_runner import init_workdir, run

def _append_jsonl(path: Path, obj: dict):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, sort_keys=True) + "\n")

def test_attack_accepts_troops_and_militia(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # tick 0: create two villages
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c1","tick":0,"player_id":"p1","type":"FOUND_VILLAGE","payload":{"name":"P1"}})
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"c2","tick":0,"player_id":"p2","type":"FOUND_VILLAGE","payload":{"name":"P2"}})
    run(str(wd), contract_path=contract, ticks=1)

    villages = json.loads((wd/"villages.json").read_text(encoding="utf-8"))["villages"]
    v1 = next(vid for vid, v in villages.items() if isinstance(v, dict) and v.get("owner_id")=="p1")
    v2 = next(vid for vid, v in villages.items() if isinstance(v, dict) and v.get("owner_id")=="p2")

    # tick 1: train militia (complete later)
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"t1","tick":1,"player_id":"p1","type":"TRAIN","payload":{"village_id":v1,"unit":"militia","count":2}})

    # tick 3: attack with troops dict
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"a1","tick":4,"player_id":"p1","type":"ATTACK","payload":{"from_village_id":v1,"to_village_id":v2,"troops":{"militia":1}}})
    # tick 4: attack with legacy militia
    _append_jsonl(wd/"commands.jsonl", {"schema":"command_v0","id":"a2","tick":4,"player_id":"p1","type":"ATTACK","payload":{"from_village_id":v1,"to_village_id":v2,"militia":1}})

    run(str(wd), contract_path=contract, ticks=12)

    reports = list((wd/"reports").glob("battle_*.json"))
    assert len(reports) >= 1
