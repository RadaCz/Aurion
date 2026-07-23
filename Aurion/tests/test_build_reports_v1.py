import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def test_build_writes_enqueue_and_finish_reports(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Seed a village for tg_1
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(contract))

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = None
    for v_id, v in (villages.get("villages") or {}).items():
        if v.get("owner_id") == "tg_1":
            vid = v_id
            break
    assert vid is not None

    # 2026-07-23: entry build costs were scaled up; a FOUND_VILLAGE seed starts with ~10
    # resources, so top up before building (this test is about build reports, not affordability).
    villages["villages"][vid]["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
    (wd / "villages.json").write_text(json.dumps(villages), encoding="utf-8")

    # Start canonical build
    tx = "b1"
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id=tx)
    run_tick(str(wd), contract_path=str(contract))

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    a = v.get("build_active")
    assert isinstance(a, dict) and a.get("active") is True
    job_id = str(a.get("job_id") or "")
    finish_tick = int(a.get("finish_tick") or 0)
    assert job_id and finish_tick > 0
    # Active job must NOT be duplicated into build_queue
    assert isinstance(v.get("build_queue"), list)
    assert len(v.get("build_queue") or []) == 0

    # Must write queued + started reports
    assert (wd / "reports" / f"build_start_{vid}_{tx}.json").exists()

    # Run until finish
    while int(json.loads((wd / "world.json").read_text(encoding="utf-8")).get("tick") or 0) <= finish_tick:
        run_tick(str(wd), contract_path=str(contract))

    assert (wd / "reports" / f"build_finished_{job_id}.json").exists()
    assert (wd / "reports" / f"build_finished_{vid}_{tx}.json").exists()
