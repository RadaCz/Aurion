"""CONTRACT std. 6 — the launcher must not erase the world on restart.

Contract: "Funguje na fresh i rozehraném světě…" — a Travian world is
persistent. Playtester iteration 3, finding S2: every `AURION.cmd play`
start wiped `game_work` (tick back to ~1, villages=[]) because
serve_and_smoke_v1 — an ephemeral smoke harness by origin — became the
product launcher while keeping its unconditional rmtree. Restarts are
routine (stack degradation), so players kept losing their villages; it
also produced guest-id collisions with stale client sessions.

Fix under test: tools.serve_and_smoke_v1.prepare_workdirs reuses an
existing valid game world by default; AURION_FRESH_WORLD=1 (CLI --fresh)
restores the wipe; studio_work stays ephemeral.
"""

from __future__ import annotations

import json
from pathlib import Path


def _make_played_world(base: Path) -> Path:
    from game.mvp.tick_runner import init_workdir, run_tick

    gwd = base / "game_work"
    gwd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=1000)
    contract = str(Path("game") / "contracts" / "game_contract_v0.json")
    for _ in range(3):
        run_tick(str(gwd), contract)
    marker = gwd / "reports" / "marker_played_world.json"
    marker.parent.mkdir(exist_ok=True)
    marker.write_text(json.dumps({"schema": "marker_v0"}), encoding="utf-8")
    return gwd


def test_launcher_reuses_existing_world_by_default_v1(tmp_path, monkeypatch):
    from tools.serve_and_smoke_v1 import prepare_workdirs

    monkeypatch.delenv("AURION_FRESH_WORLD", raising=False)
    base = tmp_path / "w"
    gwd = _make_played_world(base)
    tick_before = json.loads((gwd / "world.json").read_text(encoding="utf-8")).get("tick")
    assert int(tick_before or 0) >= 3

    gwd2, _swd, reused = prepare_workdirs(base)
    assert reused is True, (
        "CONTRACT std.6 FAIL: the launcher wiped an existing world on "
        "restart — every `AURION.cmd play` erased the player's villages "
        "(iter-3 finding S2)."
    )
    tick_after = json.loads((gwd2 / "world.json").read_text(encoding="utf-8")).get("tick")
    assert tick_after == tick_before, (tick_before, tick_after)
    assert (gwd2 / "reports" / "marker_played_world.json").is_file(), (
        "CONTRACT std.6 FAIL: reports/ lost on launcher restart"
    )


def test_launcher_reuses_world_killed_mid_write_v1(tmp_path, monkeypatch):
    """A kill inside the atomic world.json tmp+replace window must NOT turn
    a played world into a wipe — the reuse check accepts any world artifact
    and finishes the interrupted replace."""
    from tools.serve_and_smoke_v1 import prepare_workdirs

    monkeypatch.delenv("AURION_FRESH_WORLD", raising=False)
    base = tmp_path / "w"
    gwd = _make_played_world(base)
    tick_before = json.loads((gwd / "world.json").read_text(encoding="utf-8")).get("tick")
    # Simulate the mid-replace kill: world.json gone, world.json.tmp pending.
    (gwd / "world.json").replace(gwd / "world.json.tmp")

    gwd2, _swd, reused = prepare_workdirs(base)
    assert reused is True, (
        "CONTRACT std.6 FAIL: a played world whose world.json was caught "
        "mid-atomic-write got wiped on restart."
    )
    assert (gwd2 / "world.json").is_file(), "interrupted atomic write not finished"
    tick_after = json.loads((gwd2 / "world.json").read_text(encoding="utf-8")).get("tick")
    assert tick_after == tick_before
    assert (gwd2 / "reports" / "marker_played_world.json").is_file()


def test_launcher_fresh_flag_still_wipes_v1(tmp_path, monkeypatch):
    from tools.serve_and_smoke_v1 import prepare_workdirs

    base = tmp_path / "w"
    _make_played_world(base)
    monkeypatch.setenv("AURION_FRESH_WORLD", "1")
    gwd2, _swd, reused = prepare_workdirs(base)
    assert reused is False
    tick_after = json.loads((gwd2 / "world.json").read_text(encoding="utf-8")).get("tick")
    assert int(tick_after or 0) <= 1, "AURION_FRESH_WORLD=1 did not reset the world"
    assert not (gwd2 / "reports" / "marker_played_world.json").exists()
