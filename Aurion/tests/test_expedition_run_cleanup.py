import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def test_expedition_runs_cleaned_after_200_ticks(tmp_path: Path):
    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    world_path = wd / "world.json"
    world = json.loads(world_path.read_text(encoding="utf-8"))

    # Set tick high enough so cutoff (tick-200) removes old runs.
    world["tick"] = 250
    world["expedition_runs"] = {
        "old_run_1": {"run_id": "old_run_1", "player_id": "tg_1", "start_tick": 1},
        "old_run_2": {"run_id": "old_run_2", "player_id": "tg_1", "start_tick": 50},
        "new_run": {"run_id": "new_run", "player_id": "tg_1", "start_tick": 120},
    }
    world_path.write_text(json.dumps(world, indent=2, sort_keys=True), encoding="utf-8")

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract_path=contract)

    world2 = json.loads(world_path.read_text(encoding="utf-8"))
    runs2 = world2.get("expedition_runs") or {}
    assert isinstance(runs2, dict)
    assert "old_run_1" not in runs2
    assert "old_run_2" not in runs2
    assert "new_run" in runs2
