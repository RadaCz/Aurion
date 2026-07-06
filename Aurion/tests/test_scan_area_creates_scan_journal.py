from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run


def _read_json(p: Path, default: object) -> object:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def test_scan_area_creates_scan_journal(tmp_path: Path) -> None:
    workdir = tmp_path
    init_workdir(str(workdir), seed=1)
    root = Path(__file__).resolve().parents[1]
    contract = str(root / "game" / "contracts" / "game_contract_v0.json")

    # Register a player + village.
    write_command(str(workdir), "p1", "REGISTER", {"nickname": "P1", "village_name": "V", "x": 0, "y": 0}, client_request_id="reg_p1")
    run(str(workdir), contract_path=contract, ticks=1)

    # Ensure payer village has minimal resources to pay scan cost.
    vdoc = _read_json(workdir / "villages.json", {"schema": "villages_v0", "villages": {}})
    assert isinstance(vdoc, dict)
    vm = vdoc.get("villages")
    assert isinstance(vm, dict)
    vid = sorted(vm.keys())[0]
    vv = vm[vid]
    assert isinstance(vv, dict)
    res = vv.get("resources")
    if not isinstance(res, dict):
        res = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
        vv["resources"] = res
    res["wood"] = int(res.get("wood") or 0) + 5
    res["food"] = int(res.get("food") or 0) + 5
    (workdir / "villages.json").write_text(json.dumps(vdoc), encoding="utf-8")

    # Scan area.
    write_command(str(workdir), "p1", "SCAN_AREA", {"x": 1, "y": 0, "radius": 2}, client_request_id="scan_1")
    run(str(workdir), contract_path=contract, ticks=1)

    pdoc = _read_json(workdir / "players.json", {"schema": "players_v0", "players": {}})
    assert isinstance(pdoc, dict)
    p1 = (pdoc.get("players") or {}).get("p1")
    assert isinstance(p1, dict)
    sj = p1.get("scan_journal")
    assert isinstance(sj, list)
    assert len(sj) >= 1
    last = sj[-1]
    assert isinstance(last, dict)
    assert int(last.get("tick") or 0) >= 0
    assert str(last.get("event_id") or "")
