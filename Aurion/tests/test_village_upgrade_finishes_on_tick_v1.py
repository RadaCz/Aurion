import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run


def test_village_upgrade_finishes_on_tick_v1(tmp_path: Path) -> None:
    wd = str(tmp_path / "wd")
    init_workdir(wd)
    seed_demo(wd)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    write_command(wd, "tg_1", "VILLAGE_UPGRADE_START", {"village_id": "v_001", "building_id": "hq"}, client_request_id="tx_1001")
    run(wd, contract, ticks=1)

    vdoc = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    up = vdoc.get("villages", {}).get("v_001", {}).get("upgrade")
    assert isinstance(up, dict)
    job_id = str(up.get("job_id") or "")
    finish_tick = int(up.get("finish_tick") or 0)
    assert job_id
    assert finish_tick > 0

    # advance until completion
    # current tick is in world.json
    wdoc = json.loads((Path(wd) / "world.json").read_text(encoding="utf-8"))
    cur_tick = int(wdoc.get("tick") or 0)
    to_run = max(0, finish_tick - cur_tick + 1)
    run(wd, contract, ticks=to_run)

    vdoc2 = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    hq_lvl = int(vdoc2.get("villages", {}).get("v_001", {}).get("buildings", {}).get("hq") or 0)
    assert hq_lvl == 2

    rep = Path(wd) / "reports" / f"village_upgrade_finished_{job_id}.json"
    assert rep.is_file()
