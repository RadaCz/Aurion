from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command


def test_village_upgrade_reject_not_owned_has_human_hint_v1(tmp_path: Path) -> None:
    wd = str(tmp_path / "wd")
    init_workdir(wd, seed=1, season_length_ticks=60)
    seed_demo(wd)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    # Ensure tg_2 exists (minimal copy of tg_1) and flip village owner to tg_2.
    ppath = Path(wd) / "players.json"
    pdoc = json.loads(ppath.read_text(encoding="utf-8"))
    p1 = (pdoc.get("players") or {}).get("tg_1")
    assert isinstance(p1, dict)
    if "tg_2" not in (pdoc.get("players") or {}):
        p2 = deepcopy(p1)
        p2["id"] = "tg_2"
        pdoc.setdefault("players", {})["tg_2"] = p2
        ppath.write_text(json.dumps(pdoc, ensure_ascii=False, indent=2), encoding="utf-8")

    vpath = Path(wd) / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vmap = vdoc.get("villages") if isinstance(vdoc, dict) else None
    assert isinstance(vmap, dict) and vmap
    vid = sorted(vmap.keys())[0]
    v = vmap[vid]
    assert isinstance(v, dict)
    v["owner_id"] = "tg_2"
    vpath.write_text(json.dumps(vdoc, ensure_ascii=False, indent=2), encoding="utf-8")

    write_command(wd, "tg_1", "VILLAGE_UPGRADE_START", {"village_id": str(vid), "building_id": "warehouse"}, client_request_id="tx_1")
    run(wd, contract_path=contract, ticks=1)

    # Check last rejection event has reason + human_hint.
    ev_path = Path(wd) / "events.jsonl"
    evs = []
    for line in ev_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        evs.append(json.loads(line))
    rejects = [e for e in evs if isinstance(e, dict) and e.get("type") == "COMMAND_REJECTED" and isinstance(e.get("payload"), dict)]
    assert rejects, "expected COMMAND_REJECTED"
    last = rejects[-1]["payload"]
    assert last.get("command_type") == "VILLAGE_UPGRADE_START"
    assert str(last.get("reason") or "") == "village_not_owned"
    hint = last.get("human_hint")
    assert isinstance(hint, str) and hint.strip() != ""
