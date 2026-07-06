"""status.last_rejected surfaces a player's most-recent COMMAND_REJECTED.

Regression for the silent-rejection gap: a command can be queued optimistically and then rejected
at tick time (e.g. food_deficit) via a COMMAND_REJECTED event. Before, the player saw nothing.
read_status_summary now returns `last_rejected` so the client can show why the action failed.
"""

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _setup(workdir: Path) -> None:
    init_workdir(str(workdir), seed=1, season_length_ticks=1000)
    write_command(str(workdir), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg_p1")
    run(str(workdir), contract_path=_contract(), ticks=1)


def test_last_rejected_none_without_rejection(tmp_path: Path):
    wd = tmp_path / "gw"
    _setup(wd)
    s = read_status_summary(str(wd), player_id="p1")
    assert "last_rejected" in s, "status envelope must always include the last_rejected key"
    assert s["last_rejected"] is None


def test_last_rejected_surfaces_reason(tmp_path: Path):
    wd = tmp_path / "gw"
    _setup(wd)
    # Append a COMMAND_REJECTED event for p1 (as the tick would emit on food_deficit).
    ev = {
        "schema": "event_v0",
        "id": "event_test_reject",
        "execute_tick": 1,
        "type": "COMMAND_REJECTED",
        "payload": {"command_type": "TRAIN", "player_id": "p1", "reason": "food_deficit", "village_id": "v_001"},
    }
    with (wd / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev) + "\n")

    s = read_status_summary(str(wd), player_id="p1")
    lr = s.get("last_rejected")
    assert isinstance(lr, dict), f"expected last_rejected dict, got {lr!r}"
    assert lr.get("reason") == "food_deficit"
    assert lr.get("command_type") == "TRAIN"

    # A different player must not see p1's rejection.
    s2 = read_status_summary(str(wd), player_id="p2")
    assert s2.get("last_rejected") is None
