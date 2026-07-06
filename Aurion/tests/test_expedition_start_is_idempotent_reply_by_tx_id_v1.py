import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _read_events(workdir):
    p = workdir / "events.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    out = []
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        out.append(json.loads(ln))
    return out


def test_expedition_start_same_txid_is_idempotent_no_reject(tmp_path):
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
    write_command(str(wd), "p1", "EXPEDITION_START", payload, client_request_id="e0")
    run_tick(str(wd), contract_path=str(contract))

    # No second report.
    reps = list((wd / "reports").glob("expedition_started_*.json"))
    assert len(reps) == 1

    evs = _read_events(wd)
    started = [e for e in evs if e.get("type") == "EXPEDITION_STARTED"]
    assert len(started) == 1

    rejected = [e for e in evs if e.get("type") == "COMMAND_REJECTED" and (e.get("payload") or {}).get("command_type") == "EXPEDITION_START"]
    assert rejected == []
