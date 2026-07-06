import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick


def test_game_ruleset_unknown_fails_hard(tmp_path):
    wd = tmp_path / "game_workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # Force unknown ruleset
    world_path = wd / "world.json"
    world = json.load(open(world_path, "r", encoding="utf-8"))
    world["epoch_ruleset_id"] = "xxx"
    json.dump(world, open(world_path, "w", encoding="utf-8"), indent=2, sort_keys=True)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    with pytest.raises(ValueError):
        run_tick(str(wd), contract_path=contract)
