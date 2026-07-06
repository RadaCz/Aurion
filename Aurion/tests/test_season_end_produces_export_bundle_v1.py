from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def test_season_end_produces_export_bundle_v1() -> None:
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=1, season_length_ticks=3)

        # Enable auto_freeze in world_config.
        Path(td, "world_config.json").write_text(
            json.dumps({"schema": "world_config_v1", "season": {"auto_freeze": True}}, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        # Advance ticks past season boundary.
        run_tick(td, "")
        run_tick(td, "")
        run_tick(td, "")
        run_tick(td, "")

        world = json.loads(Path(td, "world.json").read_text(encoding="utf-8"))
        assert int(world.get("frozen") or 0) == 1

        assert Path(td, "out", "season_summary.json").exists()
        assert Path(td, "out", "leaderboard.json").exists()
        assert Path(td, "out", "dominance_metrics.json").exists()
        assert Path(td, "ops", "proof_bundle.zip").exists()
