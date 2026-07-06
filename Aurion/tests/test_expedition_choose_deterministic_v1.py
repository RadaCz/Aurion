import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _start(wd: Path, contract: Path) -> str:
    write_command(str(wd), "p1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(contract))
    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    p = players["players"]["p1"]
    payload = {"x": int(p["x"]), "y": int(p["y"])}
    write_command(str(wd), "p1", "EXPEDITION_START", payload, client_request_id="e0")
    run_tick(str(wd), contract_path=str(contract))
    players2 = json.loads((wd / "players.json").read_text(encoding="utf-8"))["players"]["p1"]
    return str(players2["expedition"]["session_id"])


def test_expedition_choose_deterministic(tmp_path):
    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir()
    wd2.mkdir()

    init_workdir(str(wd1), seed=1, season_length_ticks=30)
    init_workdir(str(wd2), seed=1, season_length_ticks=30)

    c1 = wd1 / "contract.json"
    c2 = wd2 / "contract.json"
    c1.write_text("{}", encoding="utf-8")
    c2.write_text("{}", encoding="utf-8")

    sid1 = _start(wd1, c1)
    sid2 = _start(wd2, c2)
    assert sid1 == sid2

    write_command(str(wd1), "p1", "EXPEDITION_CHOOSE", {"session_id": sid1, "choice": "A"}, client_request_id="e1")
    write_command(str(wd2), "p1", "EXPEDITION_CHOOSE", {"session_id": sid2, "choice": "A"}, client_request_id="e1")
    run_tick(str(wd1), contract_path=str(c1))
    run_tick(str(wd2), contract_path=str(c2))

    r1 = list((wd1 / "reports").glob(f"expedition_choice_{sid1}_A.json"))
    r2 = list((wd2 / "reports").glob(f"expedition_choice_{sid2}_A.json"))
    assert len(r1) == 1
    assert len(r2) == 1
    j1 = json.loads(r1[0].read_text(encoding="utf-8"))
    j2 = json.loads(r2[0].read_text(encoding="utf-8"))
    assert j1["schema"] == "expedition_report_v1"
    assert j1["session_id"] == j2["session_id"]
    assert j1["choice"] == j2["choice"]
    assert j1["effects"] == j2["effects"]

    p1 = json.loads((wd1 / "players.json").read_text(encoding="utf-8"))["players"]["p1"]
    assert p1["expedition"]["active"] is False
    assert p1["expedition"]["choice_taken"] == "A"
