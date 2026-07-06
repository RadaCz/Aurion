import pytest

pytestmark = [pytest.mark.t0, pytest.mark.smoke]

import json
import subprocess
import sys
from pathlib import Path

def _write_json(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")

def test_season_rollover_tool_smoke(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    wd.mkdir(parents=True, exist_ok=True)

    # minimal world + season
    _write_json(
        wd / "world.json",
        {
            "schema": "world_v0",
            "seed": 1,
            "tick": 123,
            "frozen": False,
            "season": {"season_id": "S1", "start_tick": 0, "length_ticks": 200},
        },
    )

    # minimal leaderboard
    _write_json(
        wd / "leaderboard.json",
        {"schema": "leaderboard_v0", "items": [{"player_id": "p1", "score": 10}, {"player_id": "p2", "score": 9}]},
    )

    tool = Path("tools") / "season_rollover.py"

    # dry-run should exit 0
    r = subprocess.run(
        [sys.executable, str(tool), "--workdir", str(wd), "--dry-run"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    assert "season_rollover_v1" in r.stdout

    # apply should freeze and write report
    r2 = subprocess.run(
        [sys.executable, str(tool), "--workdir", str(wd), "--apply"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r2.returncode == 0, r2.stderr

    world = json.loads((wd / "world.json").read_text("utf-8"))
    assert world.get("frozen") is True

    rep = wd / "reports" / "season_end_S1.json"
    assert rep.exists()
    rep_obj = json.loads(rep.read_text("utf-8"))
    assert rep_obj.get("schema") == "season_end_report_v1"
    assert isinstance(rep_obj.get("leaderboard_top10"), list)
