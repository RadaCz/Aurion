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


def test_expedition_rejects_off_tile_with_human_hint_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    ensure_player_and_village(str(wd), "p1", player_name="A", village_name="V", client_request_id="t_fv")
    run(str(wd), contract_path=contract, ticks=1)

    # Player is at village tile; request expedition on adjacent tile -> reject.
    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    p = (players.get("players") or {}).get("p1") or {}
    x = int(p.get("x") or 0)
    y = int(p.get("y") or 0)

    write_command(str(wd), "p1", "EXPEDITION_START", {"x": int(x + 1), "y": int(y)}, client_request_id="e0")
    run(str(wd), contract_path=contract, ticks=1)

    evs = _events(wd)
    rejects = [e for e in evs if isinstance(e, dict) and e.get("type") == "COMMAND_REJECTED" and isinstance(e.get("payload"), dict)]
    assert rejects, "expected COMMAND_REJECTED"
    last = rejects[-1]["payload"]

    assert last.get("command_type") == "EXPEDITION_START"
    assert last.get("reason") == "expedition_not_at_location"
    hh = last.get("human_hint")
    assert isinstance(hh, str) and hh.strip() != ""
