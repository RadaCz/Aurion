"""D1.3.1: ensure_tier2_bridge lock reentrancy + concurrent safety."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

import pytest

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir
from game.persistence.workdir_persistence_v1 import get_workdir_lock
from game.world.map_content_migration_v1 import ensure_tier2_bridge_for_world


def test_nested_lock_does_not_deadlock(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    meta = json.loads((tmp_path / "world_meta.json").read_text(encoding="utf-8"))
    meta["map_radius"] = 25
    (tmp_path / "world_meta.json").write_text(canonical_dumps(meta) + "\n", encoding="utf-8")

    with get_workdir_lock(str(tmp_path)):
        ensure_tier2_bridge_for_world(str(tmp_path), map_radius=21)

    stamp = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    assert int(((stamp.get("map_content_migrations_v1") or {}).get("tier2_bridge") or {}).get("version") or 0) == 2
    assert (tmp_path / "ui" / "map_pois_v1.json").exists()


def test_concurrent_ensure_single_stamp_and_stable_projection(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    meta = json.loads((tmp_path / "world_meta.json").read_text(encoding="utf-8"))
    meta["map_radius"] = 25
    (tmp_path / "world_meta.json").write_text(canonical_dumps(meta) + "\n", encoding="utf-8")

    barrier = threading.Barrier(2)
    errors: list[str] = []

    def _worker() -> None:
        try:
            barrier.wait(timeout=5)
            ensure_tier2_bridge_for_world(str(tmp_path), map_radius=21)
        except Exception as exc:  # noqa: BLE001 - collect for assertion
            errors.append(str(exc))

    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(_worker), pool.submit(_worker)]
        done, not_done = wait(futs, timeout=15)
        assert not not_done, "concurrent ensure timed out (possible deadlock)"
        assert errors == []

    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    stamp = (world.get("map_content_migrations_v1") or {}).get("tier2_bridge") or {}
    assert int(stamp.get("version") or 0) == 2
    first = (tmp_path / "ui" / "map_pois_v1.json").read_bytes()
    ensure_tier2_bridge_for_world(str(tmp_path), map_radius=21)
    second = (tmp_path / "ui" / "map_pois_v1.json").read_bytes()
    assert first == second
