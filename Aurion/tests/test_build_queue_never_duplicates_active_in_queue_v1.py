import json

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _get_first_village_id(workdir) -> str:
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") if isinstance(villages, dict) else None
    assert isinstance(vmap, dict)
    for vid, v in vmap.items():
        if isinstance(v, dict) and v.get("owner_id") == "tg_1":
            return str(vid)
    raise AssertionError("no village for tg_1")


def test_build_queue_never_duplicates_active_in_queue_v1(tmp_path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = str(wd / "contract.json")
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    vid = _get_first_village_id(wd)

    # tx1 starts immediately
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id="tx1")
    run_tick(str(wd), contract_path=contract)

    # tx2 + tx3 enqueue
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "clay_pit"}, client_request_id="tx2")
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "iron_mine"}, client_request_id="tx3")
    run_tick(str(wd), contract_path=contract)

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    active = v.get("build_active")
    assert isinstance(active, dict)
    assert bool(active.get("active")) is True
    active_tx = str(active.get("tx_id") or "")
    active_job = str(active.get("job_id") or "")
    assert active_tx == "tx1"
    assert active_job

    bq = v.get("build_queue")
    assert isinstance(bq, list)
    assert len(bq) >= 1

    # INV-BUILD-SSOT-ACTIVE-EXCLUSIVE
    for it in bq:
        assert isinstance(it, dict)
        assert str(it.get("tx_id") or "") != active_tx
        assert str(it.get("job_id") or "") != active_job
