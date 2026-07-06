from __future__ import annotations

import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir


def test_season_resolution_artifact_written_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)
    seed_demo(wd)

    # Ensure season id is stable for the artifact
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    assert isinstance(world, dict)
    world.setdefault("season", {})
    if isinstance(world.get("season"), dict):
        world["season"]["season_id"] = "S1"
    world["tick"] = 77
    (wd / "world.json").write_text(json.dumps(world, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")

    from game.mvp.season_dominance import compute_dominance_metrics, write_season_resolution_artifact

    dom = compute_dominance_metrics(str(wd))
    doc = write_season_resolution_artifact(
        str(wd),
        end_reason="manual_test",
        dominance_metrics=dom,
        resolution=None,
    )
    assert isinstance(doc, dict)
    assert doc.get("schema") == "season_resolution_v1"
    p = wd / "out" / "season_resolution.json"
    assert p.exists()
    on_disk = json.loads(p.read_text(encoding="utf-8"))
    assert isinstance(on_disk, dict)
    assert on_disk.get("schema") == "season_resolution_v1"
    assert on_disk.get("season_id") == "S1"
    assert int(on_disk.get("tick") or 0) == 77
