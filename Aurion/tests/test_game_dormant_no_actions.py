import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def test_game_dormant_no_actions_build_rejected(tmp_path):
    wd = tmp_path / "game_workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # Prepare a dormant player (no villages required for this test)
    players_path = wd / "players.json"
    players = json.load(open(players_path, "r", encoding="utf-8"))
    players["players"]["p1"] = {"name": "P1", "created_tick": 0, "processed_requests": [], "status": "DORMANT"}
    json.dump(players, open(players_path, "w", encoding="utf-8"), indent=2, sort_keys=True)

    # Send a VILLAGE_BUILD_START command (even with a dummy village_id) and ensure it is rejected by DORMANT gate
    cmd_path = wd / "commands.jsonl"
    cmd = {
        "schema": "command_v0",
        "id": "c1",
        "tick": 0,
        "player_id": "p1",
        "type": "VILLAGE_BUILD_START",
        "payload": {"village_id": "does_not_matter", "building": "hq"},
    }
    with open(cmd_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(cmd, sort_keys=True) + "\n")

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract_path=contract)

    # COMMAND_REJECTED event should be present
    evs = [json.loads(line) for line in (wd / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert any(ev.get("type") == "COMMAND_REJECTED" and (ev.get("payload") or {}).get("reason") == "player_dormant" for ev in evs)
