import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.pve import expedition_outcome


def test_game_pve_expedition_outcome_deterministic(tmp_path):
    wd = tmp_path / "game_workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    out1 = expedition_outcome(world, "alice", tick=1)
    out2 = expedition_outcome(world, "alice", tick=1)
    assert out1 == out2


def test_game_pve_expedition_command_emits_event(tmp_path):
    wd = tmp_path / "game_workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # tick 0: create village
    (wd / "commands.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"schema": "command_v0", "id": "c1", "tick": 0, "player_id": "alice", "type": "FOUND_VILLAGE", "payload": {"name": "A"}}, sort_keys=True),
                json.dumps({"schema": "command_v0", "id": "c2", "tick": 1, "player_id": "alice", "type": "EXPEDITION", "payload": {}}, sort_keys=True),
                "",
            ]
        ),
        encoding="utf-8",
    )

    run_tick(str(wd), contract_path=contract)  # processes tick0
    run_tick(str(wd), contract_path=contract)  # processes tick1

    evs = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert any('"type": "EXPEDITION_RESOLVED"' in line for line in evs)
