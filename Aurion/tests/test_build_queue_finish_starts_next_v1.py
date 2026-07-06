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


def test_build_queue_finish_starts_next_v1(tmp_path, monkeypatch) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = str(wd / "contract.json")
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    vid = _get_first_village_id(wd)

    # Start first build
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id="tx1")
    run_tick(str(wd), contract_path=contract)

    # Enqueue second build
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "clay_pit"}, client_request_id="tx2")
    run_tick(str(wd), contract_path=contract)

    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"][vid]
    a = v.get("build_active")
    assert isinstance(a, dict)
    ft1 = int(a.get("finish_tick") or 0)
    assert ft1 > 0

    # Run ticks until first finishes
    while int(json.loads((wd / "world.json").read_text(encoding="utf-8")).get("tick") or 0) <= ft1:
        run_tick(str(wd), contract_path=contract)

    # First must have finished report
    rep1 = wd / "reports" / f"build_finished_{vid}_tx1.json"
    assert rep1.exists()

    # Second must have started (same tick or next tick, depending on engine order)
    rep2 = wd / "reports" / f"build_start_{vid}_tx2.json"
    assert rep2.exists()
    started = json.loads(rep2.read_text(encoding="utf-8"))
    assert int(started.get("finish_tick") or 0) > int(ft1)
