from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import ensure_player_and_village, write_command
from game.mvp.tick_runner import init_workdir, run


def _events(workdir: Path) -> list[dict]:
    p = workdir / "events.jsonl"
    out: list[dict] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        out.append(json.loads(line))
    return out


def test_travel_start_reject_bad_coords_has_human_hint_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    ensure_player_and_village(str(wd), "p1", player_name="A", village_name="V", client_request_id="t_fv")
    run(str(wd), contract_path=contract, ticks=1)

    # Bad coords: far outside generated map bounds.
    write_command(str(wd), "p1", "TRAVEL_START", {"to_x": 999999, "to_y": 999999}, client_request_id="t0")
    run(str(wd), contract_path=contract, ticks=1)

    evs = _events(wd)
    rejects = [e for e in evs if isinstance(e, dict) and e.get("type") == "COMMAND_REJECTED" and isinstance(e.get("payload"), dict)]
    assert rejects, "expected COMMAND_REJECTED"
    last = rejects[-1]["payload"]

    assert last.get("command_type") == "TRAVEL_START"
    assert isinstance(last.get("reason"), str) and last.get("reason")
    hh = last.get("human_hint")
    assert isinstance(hh, str) and hh.strip() != ""
