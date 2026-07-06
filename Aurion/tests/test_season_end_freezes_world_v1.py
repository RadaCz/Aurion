from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def test_season_end_freezes_world_v1() -> None:
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=2, season_length_ticks=2)
        Path(td, "world_config.json").write_text(
            json.dumps({"schema": "world_config_v1", "season": {"auto_freeze": True}}, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        run_tick(td, "")
        run_tick(td, "")
        run_tick(td, "")

        world = json.loads(Path(td, "world.json").read_text(encoding="utf-8"))
        assert bool(world.get("frozen")) is True
        assert str(world.get("freeze_reason") or "") == "season_end"
        assert str(world.get("season_status") or "") == "ENDED"
