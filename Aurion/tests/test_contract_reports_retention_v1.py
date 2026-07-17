"""CONTRACT-19b — reports/ stops growing so tick + entry stay flat on aged worlds.

The economy-guardian read storm was fixed (CONTRACT-19), but reports/ still grew
~12 production_applied_v1_tick_* files per tick unboundedly, so every full-dir
reports scan (guardian scandir, quests, questline, status) and the NTFS
large-directory write cost kept the tick multi-second on a real disk as the
world aged. Nobody needs the history — hud reads only the current tick's report
by exact name, and the deterministic proof hashes world/players/villages/audit,
not reports/. A per-tick retention prune (pure function of tick numbers) bounds
the directory so cost does not scale with world age.

Pins:
- The retention helper deletes production_applied reports older than the window
  and leaves everything else (battle/craft/…) untouched.
- A tick on an aged world (old production_applied backlog) prunes the backlog:
  reports/ is bounded, not proportional to world age.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.reports_retention_v1 import (
    DEFAULT_KEEP_TICKS,
    prune_production_applied_reports,
)

REPO = Path(__file__).resolve().parents[1]


def _mk_prod(reports: Path, tick: int, vid: str = "v1") -> None:
    (reports / f"production_applied_v1_tick_{tick}_village_{vid}.json").write_text(
        json.dumps({"schema": "production_applied_v1", "tick": tick}) + "\n", encoding="utf-8"
    )


def test_prune_keeps_window_and_spares_other_reports_v1(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    for t in range(0, 500):
        _mk_prod(reports, t)
    # Non-production reports must never be touched by retention.
    (reports / "battle_000123.json").write_text("{}", encoding="utf-8")
    (reports / "craft_abc.json").write_text("{}", encoding="utf-8")
    (reports / "salvage_xyz.json").write_text("{}", encoding="utf-8")

    removed = prune_production_applied_reports(reports, current_tick=500, keep_ticks=120)

    assert removed == 380, removed  # ticks 0..379 (cutoff = 500-120 = 380)
    names = {p.name for p in reports.iterdir()}
    assert "battle_000123.json" in names
    assert "craft_abc.json" in names
    assert "salvage_xyz.json" in names
    # ticks 380..499 survive
    assert "production_applied_v1_tick_380_village_v1.json" in names
    assert "production_applied_v1_tick_499_village_v1.json" in names
    assert "production_applied_v1_tick_379_village_v1.json" not in names


def test_prune_is_noop_before_window_v1(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    for t in range(0, 40):
        _mk_prod(reports, t)
    # World younger than the retention window -> nothing pruned (protects short
    # deterministic golden/gate runs from any prune).
    assert prune_production_applied_reports(reports, current_tick=40, keep_ticks=120) == 0
    assert len(list(reports.iterdir())) == 40


@pytest.mark.slow_io
def test_tick_bounds_reports_on_aged_world_v1(tmp_path: Path) -> None:
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    contract = str(REPO / "game" / "contracts" / "game_contract_v0.json")
    init_workdir(str(tmp_path), seed=1, season_length_ticks=100000)
    write_command(str(tmp_path), "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    run_tick(str(tmp_path), contract_path=contract)

    reports = tmp_path / "reports"
    reports.mkdir(exist_ok=True)
    # Simulate an aged world: a big backlog of old production_applied reports.
    for t in range(0, 800):
        _mk_prod(reports, t, vid="old")
    backlog = sum(1 for p in reports.glob("production_applied_v1_tick_*.json"))
    assert backlog >= 800

    # Advance the world clock and run one tick.
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    world["tick"] = 900
    (tmp_path / "world.json").write_text(json.dumps(world, sort_keys=True) + "\n", encoding="utf-8")
    run_tick(str(tmp_path), contract_path=contract)

    remaining = sorted(
        int(p.name.split("_tick_")[1].split("_village_")[0])
        for p in reports.glob("production_applied_v1_tick_*.json")
    )
    # CONTRACT-19b: the backlog is pruned to the retention window, not left
    # proportional to world age.
    assert remaining, "current tick's production report should still exist"
    assert min(remaining) >= 900 - DEFAULT_KEEP_TICKS, (
        f"CONTRACT-19b FAIL: reports older than the retention window survived "
        f"(oldest kept tick {min(remaining)} < {900 - DEFAULT_KEEP_TICKS}); reports/ "
        f"still grows with world age, so the tick and beta/start stay slow on aged worlds."
    )
    assert len(remaining) <= DEFAULT_KEEP_TICKS + 50, (
        f"reports/ not bounded: {len(remaining)} production reports remain"
    )
