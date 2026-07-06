"""D1.3.1: three-world compatibility gate for tier-2 bridge."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir
from game.world.map_content_migration_v1 import apply_tier2_bridge_migration, ensure_tier2_bridge_for_world
from game.world.map_generator import get_tile
from game.world.map_poi_anchors_v1 import tier2_anchors_for_seed, tier3_anchor_coord
from game.world.map_poi_resolver_v1 import load_persisted_tier2_anchors

GOLDEN_T1 = (6, 0)


def _write_village(wd: Path, x: int, y: int) -> None:
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vdoc["villages"]["v_gate"] = {
        "owner_id": "p1",
        "x": int(x),
        "y": int(y),
        "name": "V",
        "resources": {"wood": 1, "clay": 1, "iron": 1, "food": 1},
        "troops": {"militia": 1},
        "buildings": {},
    }
    from aurion_core.canonical_json import canonical_dumps
    (wd / "villages.json").write_text(canonical_dumps(vdoc) + "\n", encoding="utf-8")


def _t2_keys(wd: Path, seed: int = 1) -> set[str]:
    out: set[str] = set()
    for y in range(-30, 31):
        for x in range(-30, 31):
            poi = (get_tile(x, y, str(seed), workdir=str(wd)) or {}).get("poi") or {}
            if str(poi.get("type") or "") == "dungeon" and int(poi.get("tier") or 0) == 2:
                out.add(str(poi.get("key") or ""))
    return out


@pytest.mark.parametrize("scenario", ["fresh", "legacy_no_stamp", "legacy_village_collision"])
def test_tier2_world_compatibility_gate(tmp_path: Path, scenario: str) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    if scenario == "legacy_village_collision":
        default = tier2_anchors_for_seed(1)[0][:2]
        _write_village(tmp_path, default[0], default[1])
        apply_tier2_bridge_migration(str(tmp_path))
    elif scenario == "legacy_no_stamp":
        apply_tier2_bridge_migration(str(tmp_path))
    else:
        ensure_tier2_bridge_for_world(str(tmp_path), map_radius=21)

    keys = _t2_keys(tmp_path)
    assert keys == {"bandit_camp_01", "shrine_01"}

    persisted = load_persisted_tier2_anchors(str(tmp_path))
    assert persisted is not None and len(persisted) == 2
    for ax, ay, _ in persisted:
        poi = (get_tile(ax, ay, "1", workdir=str(tmp_path)) or {}).get("poi") or {}
        assert int(poi.get("tier") or 0) == 2

    # T1/T3 identity
    t1 = (get_tile(GOLDEN_T1[0], GOLDEN_T1[1], "1", workdir=str(tmp_path)) or {}).get("poi") or {}
    assert str(t1.get("key") or "") == "ruins_02"
    t3x, t3y = tier3_anchor_coord(1)
    t3 = (get_tile(t3x, t3y, "1", workdir=str(tmp_path)) or {}).get("poi") or {}
    assert str(t3.get("key") or "") == "cave_01"

    # Tutorial T2 key target exists
    bandit = next((a for a in (persisted or []) if a[2] == "bandit_camp_01"), None)
    assert bandit is not None
    bx, by, _ = bandit
    assert (get_tile(bx, by, "1", workdir=str(tmp_path)) or {}).get("poi")

    first = (tmp_path / "world.json").read_bytes()
    apply_tier2_bridge_migration(str(tmp_path))
    assert (tmp_path / "world.json").read_bytes() == first
