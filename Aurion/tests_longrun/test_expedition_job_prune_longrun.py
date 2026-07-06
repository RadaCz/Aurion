import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.longrun

from game.mvp.tick_runner import init_workdir, run_tick


def test_expedition_jobs_pruned_to_max_200(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    world_path = wd / "world.json"
    world = json.loads(world_path.read_text(encoding="utf-8"))
    jobs = {}
    for i in range(300):
        jid = f"job_{i:03d}"
        jobs[jid] = {
            "job_id": jid,
            "player_id": "tg_1",
            "mission_id": "m1",
            "depart_tick": 0,
            "arrive_tick": 999999,
            "status": "TRAVELING",
        }
    world["expedition_jobs"] = jobs
    world_path.write_text(json.dumps(world, indent=2, sort_keys=True), encoding="utf-8")

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract_path=contract)

    world2 = json.loads(world_path.read_text(encoding="utf-8"))
    jobs2 = world2.get("expedition_jobs") or {}
    assert isinstance(jobs2, dict)
    assert len(jobs2) <= 200
