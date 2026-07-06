from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir


def test_guardian_unified_runner_freezes_world_on_hard_violation_v1(tmp_path: Path) -> None:
    # Setup minimal workdir
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)

    # Create a HARD invariant violation: non-canonical studio exports/manifest.json
    (wd / "exports").mkdir(parents=True, exist_ok=True)
    # Intentionally not canonical (spaces, no sorted keys, no trailing newline)
    (wd / "exports" / "manifest.json").write_text('{"deliverables": [], "schema": "exports_manifest_v1"}', encoding="utf-8")

    # Ensure world exists and is not frozen
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    assert isinstance(world, dict)
    world["tick"] = 123
    world["frozen"] = False
    (wd / "world.json").write_text(json.dumps(world, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")

    from tools.guardian_unified_runner_v1 import run

    rc = run(workdir=str(wd), mode="freeze", out="ops/invariant_report.json")
    assert rc == 3

    # World is frozen
    world2 = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    assert isinstance(world2, dict)
    assert world2.get("frozen") is True
    assert world2.get("freeze_reason") == "guardian_invariant"
    assert int(world2.get("freeze_tick") or 0) == 123

    # Action artifact exists
    action = json.loads((wd / "ops" / "guardian_action.json").read_text(encoding="utf-8"))
    assert isinstance(action, dict)
    assert action.get("schema") == "guardian_action_v1"
    assert action.get("world_frozen") is True
