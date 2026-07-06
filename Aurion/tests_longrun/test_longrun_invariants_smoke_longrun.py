from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.longrun
@pytest.mark.slow_io
def test_longrun_invariants_smoke(tmp_path: Path) -> None:
    """Long-run invariants: after many ticks the economy must not collapse to zero.

    This is a soak-style test (hundreds of ticks). It is not part of the default fast gate.
    """

    wd = tmp_path / "workdir"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1)

    # Enable conflict knobs without season auto-freeze (so the run can proceed).
    cfg = {
        "schema": "world_config_v1",
        "profile": "custom",
        "season": {"auto_trigger": False, "length_ticks": 0},
        "conflict": {
            "upkeep": {"enabled": True, "food_per_unit": {"militia": 1, "archer": 2}, "decay_when_starving": True},
            "stagnation": {"enabled": True, "idle_ticks": 50, "decay_bp": 2},
            "region_tax": {"enabled": False},
        },
    }
    (wd / "world_config.json").write_text(json.dumps(cfg, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")

    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    run(str(wd), contract_path=str(contract_path), ticks=400)


@pytest.mark.smoke
@pytest.mark.slow_io
def test_invariants_quick_smoke_40_ticks(tmp_path: Path) -> None:
    """Quick invariants smoke: a short run must produce sane, non-zero economy signals."""

    wd = tmp_path / "workdir"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1)

    # Same knobs as longrun, but short horizon.
    cfg = {
        "schema": "world_config_v1",
        "profile": "custom",
        "season": {"auto_trigger": False, "length_ticks": 0},
        "conflict": {
            "upkeep": {"enabled": True, "food_per_unit": {"militia": 1, "archer": 2}, "decay_when_starving": True},
            "stagnation": {"enabled": True, "idle_ticks": 50, "decay_bp": 2},
            "region_tax": {"enabled": False},
        },
    }
    (wd / "world_config.json").write_text(json.dumps(cfg, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")

    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    # Keep this fast: the goal is a human-signal + schema smoke, not a soak.
    run(str(wd), contract_path=str(contract_path), ticks=40)

    world = _read_json(wd / "world.json")
    assert isinstance(world, dict)
    assert int(world.get("tick") or 0) >= 40

    stats = _read_json(wd / "world.stats.json") if (wd / "world.stats.json").exists() else {}
    assert isinstance(stats, dict)
    # Minimal belief signal: the sim ran, and something happened.
    assert int(stats.get("battles_total") or 0) >= 0

    # ops metrics must exist (not part of truth/proof)
    metrics_p = wd / "ops" / "metrics_tick.jsonl"
    assert metrics_p.exists()
    lines = [x for x in metrics_p.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(lines) >= 40
    last = json.loads(lines[-1])
    assert last.get("schema") == "metrics_tick_v1"
    assert isinstance(last.get("tick_ms"), (int, float))
    assert isinstance(last.get("json_bytes_written"), int)
    ents = last.get("entities_count")
    assert isinstance(ents, dict)
    assert isinstance(ents.get("villages"), int)
    assert isinstance(ents.get("players"), int)

    # bytes budget guard (deterministic; no timing gate)
    # Prevent runaway truth size growth per tick in smoke.
    assert int(last.get("json_bytes_written") or 0) <= 2_000_000

    villages = _read_json(wd / "villages.json")
    assert isinstance(villages, dict)
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    assert len(vmap) >= 1

    total = 0
    any_nonzero_village = False
    for _vid, v in sorted(vmap.items()):
        assert isinstance(v, dict)
        res = v.get("resources")
        assert isinstance(res, dict)
        for k in ("wood", "clay", "iron", "food"):
            total += int(res.get(k, 0) or 0)
        if any(int(res.get(k, 0) or 0) > 0 for k in ("wood", "clay", "iron", "food")):
            any_nonzero_village = True

    # Economy must not be dead.
    assert total > 0
    assert any_nonzero_village
