import json
from pathlib import Path

import pytest

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def test_research_finish_before_start_fails_fast_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    seed_demo(str(wd))

    # Break invariant: finish_tick < start_tick.
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = villages.get("villages", {}).get("v_001")
    assert isinstance(v, dict)
    v["research"] = {
        "schema": "research_state_v1",
        "active": True,
        "research_key": "industry_1",
        "start_tick": 10,
        "finish_tick": 9,
        "source_tx_id": "broken",
    }
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with pytest.raises(Exception) as ei:
        run_tick(str(wd), contract_path=str(contract))
    assert "village_research_finish_before_start" in str(ei.value)
