import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _read_reports(wd: Path):
    return (wd / "reports").glob("expedition_started_*.json")


def test_expedition_start_deterministic_same_seed(tmp_path):
    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir()
    wd2.mkdir()

    init_workdir(str(wd1), seed=1, season_length_ticks=30)
    init_workdir(str(wd2), seed=1, season_length_ticks=30)

    contract1 = wd1 / "contract.json"
    contract2 = wd2 / "contract.json"
    contract1.write_text("{}", encoding="utf-8")
    contract2.write_text("{}", encoding="utf-8")

    # Seed player and village so player has x/y
    write_command(str(wd1), "p1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    write_command(str(wd2), "p1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd1), contract_path=str(contract1))
    run_tick(str(wd2), contract_path=str(contract2))

    players1 = json.loads((wd1 / "players.json").read_text(encoding="utf-8"))
    players2 = json.loads((wd2 / "players.json").read_text(encoding="utf-8"))
    p1a = players1["players"]["p1"]
    p1b = players2["players"]["p1"]
    assert int(p1a["x"]) == int(p1b["x"])
    assert int(p1a["y"]) == int(p1b["y"])

    payload = {"x": int(p1a["x"]), "y": int(p1a["y"])}

    write_command(str(wd1), "p1", "EXPEDITION_START", payload, client_request_id="e0")
    write_command(str(wd2), "p1", "EXPEDITION_START", payload, client_request_id="e0")
    run_tick(str(wd1), contract_path=str(contract1))
    run_tick(str(wd2), contract_path=str(contract2))

    reps1 = list(_read_reports(wd1))
    reps2 = list(_read_reports(wd2))
    assert len(reps1) == 1
    assert len(reps2) == 1

    r1 = json.loads(reps1[0].read_text(encoding="utf-8"))
    r2 = json.loads(reps2[0].read_text(encoding="utf-8"))

    assert r1["schema"] == "expedition_report_v1"
    assert r2["schema"] == "expedition_report_v1"
    assert r1["session_id"] == r2["session_id"]
    assert r1["node_id"] == r2["node_id"]
    assert r1["choices"] == r2["choices"]
    assert r1["start_tick"] == r2["start_tick"]
