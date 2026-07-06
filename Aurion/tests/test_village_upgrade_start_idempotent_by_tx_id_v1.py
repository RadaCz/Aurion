import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run


def test_village_upgrade_start_idempotent_by_tx_id_v1(tmp_path: Path) -> None:
    wd = str(tmp_path / "wd")
    init_workdir(wd)
    seed_demo(wd)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    tx = "tx_777"
    payload = {"village_id": "v_001", "building_id": "hq"}

    write_command(wd, "tg_1", "VILLAGE_UPGRADE_START", payload, client_request_id=tx)
    run(wd, contract, ticks=1)

    # repeat exact same tx
    write_command(wd, "tg_1", "VILLAGE_UPGRADE_START", payload, client_request_id=tx)
    run(wd, contract, ticks=1)

    reports = list((Path(wd) / "reports").glob("village_upgrade_started_*.json"))
    assert len(reports) == 1

    vdoc = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    up = vdoc.get("villages", {}).get("v_001", {}).get("upgrade")
    assert isinstance(up, dict)
    assert up.get("active") is True
    assert up.get("tx_id") == tx
