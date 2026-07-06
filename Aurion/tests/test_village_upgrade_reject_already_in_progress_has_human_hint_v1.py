from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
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


def test_village_upgrade_reject_already_in_progress_has_human_hint_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    write_command(str(wd), "tg_1", "VILLAGE_UPGRADE_START", {"village_id": "v_001", "building_id": "hq"}, client_request_id="tx_2001")
    run(str(wd), contract_path=contract, ticks=1)

    # second upgrade while first active should reject
    write_command(str(wd), "tg_1", "VILLAGE_UPGRADE_START", {"village_id": "v_001", "building_id": "barracks"}, client_request_id="tx_2002")
    run(str(wd), contract_path=contract, ticks=1)

    evs = _events(wd)
    rejects = [e for e in evs if isinstance(e, dict) and e.get("type") == "COMMAND_REJECTED" and isinstance(e.get("payload"), dict)]
    assert rejects, "expected COMMAND_REJECTED"
    last = rejects[-1]["payload"]

    assert last.get("command_type") == "VILLAGE_UPGRADE_START"
    assert last.get("reason") == "village_upgrade_already_in_progress"
    hh = last.get("human_hint")
    assert isinstance(hh, str) and hh.strip() != ""
