import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_auto_dormant_when_player_loses_last_village(tmp_path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Tick 0: create a village for p1
    cmd = {
        "schema": "command_v0",
        "id": "c1",
        "tick": 0,
        "player_id": "p1",
        "type": "FOUND_VILLAGE",
        "payload": {"x": 1, "y": 1, "name": "P1"},
    }
    # commands.jsonl is append-only
    (wd / "commands.jsonl").write_text(json.dumps(cmd, sort_keys=True) + "\n", encoding="utf-8")
    run_tick(str(wd), contract_path=contract)

    players0 = _read_json(wd / "players.json")
    assert players0["players"]["p1"]["status"] == "ACTIVE"

    # Remove the village (simulate loss/transfer in this MVP)
    villages = _read_json(wd / "villages.json")
    villages["villages"] = {}
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True), encoding="utf-8")

    # Tick 1: refresh should set player to DORMANT
    run_tick(str(wd), contract_path=contract)
    players1 = _read_json(wd / "players.json")
    assert players1["players"]["p1"]["status"] == "DORMANT"
