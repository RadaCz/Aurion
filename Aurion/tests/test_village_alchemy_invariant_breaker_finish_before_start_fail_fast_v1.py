import json
from pathlib import Path

import pytest

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def test_village_alchemy_invariant_breaker_finish_before_start_fail_fast_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")
    seed_demo(str(wd))

    run_tick(str(wd), contract_path=str(contract))

    villages_path = wd / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vid = "v_001"
    v = villages["villages"][vid]
    v["alchemy"] = {
        "schema": "alchemy_state_v1",
        "active": True,
        "recipe_id": "tonic_small",
        "source_tx_id": "tx_bad",
        "start_tick": 10,
        "finish_tick": 9,
    }
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")

    with pytest.raises(Exception) as e:
        run_tick(str(wd), contract_path=str(contract))
    assert "village_alchemy_finish_before_start" in str(e.value)
