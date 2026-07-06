import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def test_expedition_start_idempotent_same_txid(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    write_command(str(wd), "p1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(contract))

    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    p = players["players"]["p1"]
    payload = {"x": int(p["x"]), "y": int(p["y"])}

    write_command(str(wd), "p1", "EXPEDITION_START", payload, client_request_id="e0")
    run_tick(str(wd), contract_path=str(contract))

    # Duplicate with same txid: must not create a second report.
    write_command(str(wd), "p1", "EXPEDITION_START", payload, client_request_id="e0")
    run_tick(str(wd), contract_path=str(contract))

    reps = list((wd / "reports").glob("expedition_started_*.json"))
    assert len(reps) == 1

    p2 = json.loads((wd / "players.json").read_text(encoding="utf-8"))["players"]["p1"]
    ex = p2.get("expedition") or {}
    assert ex.get("active") is True
    assert isinstance(ex.get("session_id"), str) and ex.get("session_id")
