import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def test_scout_send_creates_report(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Register player + spawn village (gives coords)
    write_command(
        str(wd),
        "tg_1",
        "REGISTER",
        {"nickname": "A", "village_name": "V", "x": 1, "y": 1},
        client_request_id="reg_v",
    )
    run_tick(str(wd), contract_path=str(contract))

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = None
    vx = vy = 0
    for v_id, v in (villages.get("villages") or {}).items():
        if v.get("owner_id") == "tg_1":
            vid = v_id
            vx = int(v.get("x"))
            vy = int(v.get("y"))
            break
    assert vid is not None

    # Scouting now costs scouts (slice 2): give the village some before sending.
    villages["villages"][vid].setdefault("troops", {})["scout"] = 3
    (wd / "villages.json").write_text(json.dumps(villages), encoding="utf-8")

    # Send scout to own tile (distance 0 => arrive in 1 tick)
    write_command(
        str(wd),
        "tg_1",
        "SCOUT_SEND",
        {"to_x": vx, "to_y": vy},
        client_request_id="sc1",
    )
    run_tick(str(wd), contract_path=str(contract))  # apply SCOUT_SEND

    # Next tick should resolve
    run_tick(str(wd), contract_path=str(contract))

    # Scout report file exists
    rdir = wd / "reports"
    assert rdir.exists()
    files = [p.name for p in rdir.glob("scout_*.json")]
    assert files, "expected scout report file"
    rep = json.loads((rdir / files[0]).read_text(encoding="utf-8"))
    assert rep.get("schema") == "scout_report_v0"
    payload = rep.get("payload") or {}
    assert payload.get("player_id") == "tg_1"
    assert int(payload.get("to_x")) == vx
    assert int(payload.get("to_y")) == vy
