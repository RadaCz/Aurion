from __future__ import annotations

import json
import shutil
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps

from game.client_writer import write_command, ensure_player_and_village
from game.mvp.tick_runner import init_workdir, run


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_travel_start_deterministic_same_seed_same_state_same_job_id(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    init_workdir(str(baseline), seed=1, season_length_ticks=50)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    ensure_player_and_village(str(baseline), "p1", player_name="Alice", village_name="A", client_request_id="t_fv")
    run(str(baseline), contract_path=contract, ticks=1)

    # Snapshot baseline to two independent workdirs (state-identical).
    wdA = tmp_path / "wdA"
    wdB = tmp_path / "wdB"
    shutil.copytree(baseline, wdA)
    shutil.copytree(baseline, wdB)

    def _do(wd: Path) -> dict:
        players = _load_json(wd / "players.json")
        p = (players.get("players") or {}).get("p1") or {}
        x = int(p.get("x") or 0)
        y = int(p.get("y") or 0)
        payload = {"to_x": int(x + 3), "to_y": int(y)}
        write_command(str(wd), "p1", "TRAVEL_START", payload, client_request_id="t0")
        run(str(wd), contract_path=contract, ticks=1)
        reps = sorted((wd / "reports").glob("travel_started_*.json"))
        assert reps, "expected travel_started report"
        return _load_json(reps[-1])

    repA = _do(wdA)
    repB = _do(wdB)

    # Deterministic: job_id and arrive_tick match across identical state.
    assert repA.get("job_id") == repB.get("job_id")
    assert int(repA.get("arrive_tick") or 0) == int(repB.get("arrive_tick") or 0)
    assert repA.get("from") == repB.get("from")
    assert repA.get("to") == repB.get("to")

    # Canonical JSON stable (optional extra signal).
    assert canonical_dumps(repA) == canonical_dumps(repB)
