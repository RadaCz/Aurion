import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def test_village_research_start_finish_is_tick_based_and_fail_closed(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))
    contract_path = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    villages_p = wd / "villages.json"
    vdoc = _read_json(villages_p)
    vmap = vdoc.get("villages") or {}
    assert isinstance(vmap, dict) and vmap
    vid = None
    for k in sorted(vmap.keys()):
        vv = vmap.get(k)
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == "tg_1":
            vid = k
            break
    assert isinstance(vid, str) and vid
    vx = int(vmap[vid].get("x") or 0)
    vy = int(vmap[vid].get("y") or 0)

    # Ensure player is on the village tile (map gate)
    players_p = wd / "players.json"
    pdoc = _read_json(players_p)
    pdoc["players"]["tg_1"]["x"] = vx
    pdoc["players"]["tg_1"]["y"] = vy
    _write_json(players_p, pdoc)

    # Start research on-tile
    w0 = _read_json(wd / "world.json")
    t0 = int(w0.get("tick") or 0)
    s = write_command(
        workdir=str(wd),
        tick=t0,
        command_type="RESEARCH_START",
        player_id="tg_1",
        payload={"village_id": vid, "research_key": "industry_1"},
        client_request_id="tx_rs_1",
    )
    assert s.get("status") == "ok"
    run_tick(workdir=str(wd), contract_path=contract_path)

    vdoc2 = _read_json(villages_p)
    rs = (vdoc2["villages"][vid].get("research") or {})
    assert rs.get("schema") == "research_state_v1"
    assert rs.get("active") is True
    assert rs.get("research_key") == "industry_1"
    finish_tick = int(rs.get("finish_tick") or 0)
    assert finish_tick > 0
    assert (wd / "reports" / f"research_start_{vid}_tx_rs_1.json").exists()

    # Busy gate: different tx must not override
    w1 = _read_json(wd / "world.json")
    t1 = int(w1.get("tick") or 0)
    s2 = write_command(
        workdir=str(wd),
        tick=t1,
        command_type="RESEARCH_START",
        player_id="tg_1",
        payload={"village_id": vid, "research_key": "industry_1"},
        client_request_id="tx_rs_2",
    )
    assert s2.get("status") == "ok"
    run_tick(workdir=str(wd), contract_path=contract_path)
    # No start report for tx_rs_2 (reject has no side effects)
    assert not (wd / "reports" / f"research_start_{vid}_tx_rs_2.json").exists()

    # Off-tile reject: move player away and attempt start on another tick
    pdoc = _read_json(players_p)
    pdoc["players"]["tg_1"]["x"] = int(pdoc["players"]["tg_1"]["x"]) + 1
    _write_json(players_p, pdoc)
    w2 = _read_json(wd / "world.json")
    t2 = int(w2.get("tick") or 0)
    s3 = write_command(
        workdir=str(wd),
        tick=t2,
        command_type="RESEARCH_START",
        player_id="tg_1",
        payload={"village_id": vid, "research_key": "industry_1"},
        client_request_id="tx_rs_offtile",
    )
    assert s3.get("status") == "ok"
    run_tick(workdir=str(wd), contract_path=contract_path)
    assert not (wd / "reports" / f"research_start_{vid}_tx_rs_offtile.json").exists()

    # Advance ticks to finish
    world_p = wd / "world.json"
    while True:
        wdoc = _read_json(world_p)
        # Ensure we process the finish_tick itself.
        if int(wdoc.get("tick") or 0) > finish_tick:
            break
        run_tick(workdir=str(wd), contract_path=contract_path)

    vdoc3 = _read_json(villages_p)
    rs3 = (vdoc3["villages"][vid].get("research") or {})
    assert rs3.get("active") is False
    done = vdoc3["villages"][vid].get("research_done")
    assert isinstance(done, list) and "industry_1" in done
    assert any(p.name.startswith(f"research_finish_{vid}_industry_1_") for p in (wd / "reports").glob(f"research_finish_{vid}_industry_1_*.json"))
