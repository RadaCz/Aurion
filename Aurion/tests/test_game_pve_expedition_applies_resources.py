import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.pve import expedition_outcome


def test_game_pve_expedition_applies_effect(tmp_path):
    wd = tmp_path / "game_workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # tick 0: found a village
    (wd / "commands.jsonl").write_text(
        json.dumps({"schema":"command_v0","id":"c1","tick":0,"player_id":"alice","type":"FOUND_VILLAGE","payload":{"name":"Alpha"}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    run_tick(str(wd), contract_path=contract)

    # tick 1: expedition
    with open(wd / "commands.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"schema":"command_v0","id":"c2","tick":1,"player_id":"alice","type":"EXPEDITION","payload":{}}, sort_keys=True) + "\n")

    out = expedition_outcome(json.load(open(wd / "world.json", "r", encoding="utf-8")), "alice", 1)

    # apply tick 1
    run_tick(str(wd), contract_path=contract)

    villages = json.load(open(wd / "villages.json", "r", encoding="utf-8"))["villages"]
    vid = sorted(villages.keys())[0]
    v = villages[vid]

    if out.get("type") == "LOOT":
        # at least one resource increased
        assert any(int(v["resources"].get(k, 0)) > 0 for k in ("wood", "clay", "iron", "food"))
    else:
        # encounter: can reduce militia; we just assert event exists and no crash
        assert out.get("type") == "ENCOUNTER"

    events = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert any("EXPEDITION_RESOLVED" in line for line in events)
