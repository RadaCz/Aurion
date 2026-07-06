import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def test_game_dao_proposal_apply_start_new_epoch(tmp_path):
    wd = tmp_path / "game_workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # Seed a proposal with 2 YES votes so that governance can apply at the start of tick 0.
    # Add players for voting power snapshot
    players_path = wd / "players.json"
    players = json.load(open(players_path, "r", encoding="utf-8"))
    players["players"]["p1"] = {}
    players["players"]["p2"] = {}
    json.dump(players, open(players_path, "w", encoding="utf-8"), indent=2, sort_keys=True)
    
    world_path = wd / "world.json"
    world = json.load(open(world_path, "r", encoding="utf-8"))
    world["epoch_id"] = 1
    world["epoch_ruleset_id"] = "base_v1"
    world.setdefault("governance", {"proposal_seq": 0, "active_proposals": [], "accepted_proposals": []})
    world["governance"]["active_proposals"] = [
        {
            "proposal_id": "P1-000001",
            "type": "START_NEW_EPOCH",
            "created_by": "p1",
            "created_tick": 0,
            "payload": {},
            "votes": {"yes": ["p1", "p2"], "no": []},
        }
    ]
    json.dump(world, open(world_path, "w", encoding="utf-8"), indent=2, sort_keys=True)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract_path=contract)

    world2 = json.load(open(world_path, "r", encoding="utf-8"))
    assert world2["epoch_id"] == 2

    # Ensure an EPOCH_STARTED event was emitted
    ev_lines = (wd / "events.jsonl").read_text(encoding="utf-8").strip().splitlines()
    events = [json.loads(x) for x in ev_lines if x.strip()]
    assert any(e.get("type") == "EPOCH_STARTED" for e in events)
