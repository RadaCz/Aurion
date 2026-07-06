import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def test_expedition_choose_rejects_bad_choice_with_hint(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    write_command(str(wd), "p1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(contract))

    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))["players"]["p1"]
    payload = {"x": int(players["x"]), "y": int(players["y"])}

    write_command(str(wd), "p1", "EXPEDITION_START", payload, client_request_id="e0")
    run_tick(str(wd), contract_path=str(contract))

    sid = json.loads((wd / "players.json").read_text(encoding="utf-8"))["players"]["p1"]["expedition"]["session_id"]

    # Invalid choice
    write_command(str(wd), "p1", "EXPEDITION_CHOOSE", {"session_id": sid, "choice": "Z"}, client_request_id="e1")
    run_tick(str(wd), contract_path=str(contract))

    events = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    # Find last COMMAND_REJECTED line
    rej = None
    for line in reversed(events):
        if "COMMAND_REJECTED" in line and "expedition_bad_choice" in line:
            rej = line
            break
    assert rej is not None
    # Hint must exist somewhere on the line (ui hint string)
    assert "hint" in rej or "human_hint" in rej
