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


def test_build_queue_enqueues_when_active_v1(tmp_path, monkeypatch) -> None:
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

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    assert isinstance(v.get("build_active"), dict)
    assert str(v["build_active"].get("tx_id") or "") == "tx1"
    assert isinstance(v.get("build_queue"), list)
    assert len(v.get("build_queue") or []) == 0

    # tx2 enqueues while active is running
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "clay_pit"}, client_request_id="tx2")
    run_tick(str(wd), contract_path=contract)

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    bq = v.get("build_queue")
    assert isinstance(bq, list)
    assert len(bq) == 1
    assert str((bq[0] or {}).get("tx_id") or "") == "tx2"

    # start report must exist (queued=true)
    rep = wd / "reports" / f"build_start_{vid}_tx2.json"
    assert rep.exists()

    # idempotence: repeat tx2 -> no new queue items, no duplicate report
    rep_text = rep.read_text(encoding="utf-8")
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "clay_pit"}, client_request_id="tx2")
    run_tick(str(wd), contract_path=contract)
    villages2 = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v2 = villages2["villages"][vid]
    bq2 = v2.get("build_queue")
    assert isinstance(bq2, list)
    assert len(bq2) == 1
    assert rep.read_text(encoding="utf-8") == rep_text
