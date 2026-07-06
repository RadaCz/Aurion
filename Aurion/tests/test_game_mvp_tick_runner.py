import os, json, shutil
from pathlib import Path
from game.mvp.tick_runner import init_workdir, run_tick

def test_game_mvp_tick_runner_deterministic(tmp_path):
    wd = tmp_path / "game_workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # append deterministic commands at tick 0
    cmd_path = wd / "commands.jsonl"
    cmds = [
        {"schema":"command_v0","id":"c1","tick":0,"player_id":"p1","type":"FOUND_VILLAGE","payload":{"name":"Alpha"}},
        {"schema":"command_v0","id":"c2","tick":0,"player_id":"p2","type":"FOUND_VILLAGE","payload":{"name":"Beta"}},
    ]
    with open(cmd_path, "a", encoding="utf-8") as f:
        for c in cmds:
            f.write(json.dumps(c, sort_keys=True)+"\n")

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    r1 = run_tick(str(wd), contract_path=contract)
    # After tick0 processed, world.tick should be 1
    world = json.load(open(wd / "world.json", "r", encoding="utf-8"))
    assert world["tick"] == 1
    villages = json.load(open(wd / "villages.json", "r", encoding="utf-8"))["villages"]
    assert len([vid for vid,v in villages.items() if isinstance(v,dict) and v.get('owner_id')!='npc_0']) == 2

    # running again without new commands is deterministic and increments tick
    r2 = run_tick(str(wd), contract_path=contract)
    world2 = json.load(open(wd / "world.json", "r", encoding="utf-8"))
    assert world2["tick"] == 2

    # proof exists
    run0 = wd / "runs" / "tick_000000" / "proof.json"
    assert run0.exists()
