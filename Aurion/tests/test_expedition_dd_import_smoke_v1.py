from __future__ import annotations

from pathlib import Path


def test_expedition_dd_import_smoke_v1(tmp_path: Path) -> None:
    """DD mode adapter module must import and start a run without ImportError."""

    # Local import so this test fails fast if the module name is wrong.
    from game.mvp.tick_runner import init_workdir
    from game.mvp.expeditions_dd_v1 import dd_start_run

    workdir = tmp_path / "work"
    workdir.mkdir(parents=True, exist_ok=True)
    init_workdir(str(workdir), seed=1)

    r = dd_start_run(str(workdir), tick=1, player_id="p1", expedition_id="dd_t1_smoke")
    assert isinstance(r, dict)
    assert r.get("ok") is True
    assert isinstance(r.get("node_id"), str)
    assert len(str(r.get("node_id") or "")) > 0
