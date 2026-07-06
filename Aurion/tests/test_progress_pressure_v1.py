from __future__ import annotations

import json
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.mvp.demo_seed import seed_demo
from game.mvp.map_guidance import compute_map_guidance_v1
from game.mvp.progress_pressure import compute_progress_pressure_v1
from game.world.map_generator import get_tile


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_activity_index(*, workdir: Path, player_id: str, last_tick: int) -> None:
    ops = workdir / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    idx = {
        "schema": "activity_index_v0",
        "last_tick": int(last_tick),
        "count": 1,
        "per_player": {str(player_id): {"last_tick": int(last_tick), "last_type": "test"}},
    }
    (ops / "activity_index.json").write_text(canonical_dumps(idx) + "\n", encoding="utf-8")


def _find_scanned_dungeon(seed: str) -> tuple[int, int]:
    for y in range(-10, 11):
        for x in range(-10, 11):
            t = get_tile(int(x), int(y), str(seed))
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
                return (int(x), int(y))
    raise AssertionError("No dungeon found in [-10,10] window")


def test_progress_pressure_stagnation_storage_full_unused_key_high_v1(tmp_path: Path) -> None:
    wd = tmp_path
    seed_demo(str(wd))
    meta = _read_json(wd / "world_meta.json")
    seed = str(meta.get("world_seed", "1"))

    dx, dy = _find_scanned_dungeon(seed)

    players = _read_json(wd / "players.json")
    ps = players.get("players") if isinstance(players, dict) else None
    assert isinstance(ps, dict)
    p = ps["tg_1"]
    assert isinstance(p, dict)
    p["x"] = 0
    p["y"] = 0
    p["seen_tiles"] = [{"x": 0, "y": 0}, {"x": dx, "y": dy}]
    p["scanned_tiles"] = [{"x": dx, "y": dy}]
    _write_json(wd / "players.json", players)

    # Provide a dungeon key.
    _write_json(wd / "items.json", {"schema": "items_v1", "players": {"tg_1": {"fungible": {"key/dungeon_t2": 1}}}})

    mg = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    assert mg.get("schema") == "map_guidance_v1"
    rt = mg.get("recommended_target")
    assert isinstance(rt, dict)
    assert rt.get("kind") == "dungeon"

    # Simulate inactivity.
    _write_activity_index(workdir=wd, player_id="tg_1", last_tick=0)
    tick = 50

    panel = {
        "schema": "village_panel_v2",
        "tick": int(tick),
        "production": {
            "schema": "production_hint_v2",
            "per_tick": {"wood": 1, "clay": 1, "iron": 1, "food": 1},
            "caps": {"wood": 100, "clay": 100, "iron": 100, "food": 100},
            "current": {"wood": 100, "clay": 0, "iron": 0, "food": 0},
            "breakdown": {"base_per_tick": {"wood": 1, "clay": 1, "iron": 1, "food": 1}, "mods": []},
        },
        "sections": [
            {
                "kind": "upgrade",
                "active": None,
                "options": [],
            },
            {
                "kind": "research",
                "active": None,
                "options": [
                    {
                        "key": "industry_1",
                        "duration_ticks": 10,
                        "cost": {"wood": 1, "clay": 1, "iron": 1, "food": 1},
                        "can_start": True,
                        "reasons": [],
                        "cta": {"command_type": "RESEARCH_START", "payload": {"village_id": "v1", "research_key": "industry_1"}},
                    }
                ],
            },
            {
                "kind": "alchemy",
                "active": None,
                "options": [],
            },
        ],
        "suggested_action": {
            "kind": "research",
            "key": "industry_1",
            "cta": {"command_type": "RESEARCH_START", "payload": {"village_id": "v1", "research_key": "industry_1"}},
        },
    }

    pp = compute_progress_pressure_v1(
        workdir=str(wd),
        tick=tick,
        player_id="tg_1",
        player_doc=p,
        village_panel=panel,
        map_guidance=mg,
        stagnation_ticks=20,
    )
    assert pp["schema"] == "progress_pressure_v1"
    assert pp["level"] == "high"
    assert "PRESSURE_STORAGE_FULL" in pp["reasons"]
    assert "PRESSURE_STAGNATION" in pp["reasons"]
    assert "PRESSURE_UNUSED_KEY" in pp["reasons"]
    assert "PRESSURE_RESEARCH_AVAILABLE" in pp["reasons"]
    assert isinstance(pp.get("suggested_action_override"), dict)

    # Determinism: repeated call == identical.
    pp2 = compute_progress_pressure_v1(
        workdir=str(wd),
        tick=tick,
        player_id="tg_1",
        player_doc=p,
        village_panel=panel,
        map_guidance=mg,
        stagnation_ticks=20,
    )
    assert pp == pp2


def test_progress_pressure_null_when_active_job_v1(tmp_path: Path) -> None:
    wd = tmp_path
    seed_demo(str(wd))
    players = _read_json(wd / "players.json")
    ps = players.get("players") if isinstance(players, dict) else None
    assert isinstance(ps, dict)
    p = ps["tg_1"]
    assert isinstance(p, dict)

    panel = {
        "schema": "village_panel_v2",
        "tick": 10,
        "production": {"schema": "production_hint_v2", "per_tick": {}, "caps": {}, "current": {}, "breakdown": {"base_per_tick": {}, "mods": []}},
        "sections": [
            {"kind": "research", "active": {"active": True, "key": "k", "source_tx_id": "t", "start_tick": 1, "finish_tick": 2, "remaining_ticks": 0}, "options": []}
        ],
        "suggested_action": None,
    }
    pp = compute_progress_pressure_v1(
        workdir=str(wd),
        tick=10,
        player_id="tg_1",
        player_doc=p,
        village_panel=panel,
        map_guidance=None,
        stagnation_ticks=20,
    )
    assert pp["schema"] == "progress_pressure_v1"
    assert pp["level"] == "none"
    assert pp["reasons"] == []
    assert pp["suggested_action_override"] is None


def test_progress_pressure_key_holder_without_scanned_dungeon_prompts_find_v1(tmp_path: Path) -> None:
    wd = tmp_path
    seed_demo(str(wd))
    meta = _read_json(wd / "world_meta.json")
    seed = str(meta.get("world_seed", "1"))

    players = _read_json(wd / "players.json")
    ps = players.get("players") if isinstance(players, dict) else None
    assert isinstance(ps, dict)
    p = ps["tg_1"]
    assert isinstance(p, dict)
    p["x"] = 0
    p["y"] = 0
    p["seen_tiles"] = [{"x": 0, "y": 0}]
    p["scanned_tiles"] = []
    _write_json(wd / "players.json", players)

    # Provide a dungeon key.
    _write_json(wd / "items.json", {"schema": "items_v1", "players": {"tg_1": {"fungible": {"key/dungeon_t3": 1}}}})

    mg = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    rt = mg.get("recommended_target")
    assert isinstance(rt, dict)
    assert rt.get("kind") == "expedition"

    # Simulate inactivity.
    _write_activity_index(workdir=wd, player_id="tg_1", last_tick=0)
    tick = 50

    panel = {
        "schema": "village_panel_v2",
        "tick": int(tick),
        "production": {"schema": "production_hint_v2", "per_tick": {}, "caps": {}, "current": {}, "breakdown": {"base_per_tick": {}, "mods": []}},
        "sections": [{"kind": "upgrade", "active": None, "options": []}],
        "suggested_action": None,
    }

    pp = compute_progress_pressure_v1(
        workdir=str(wd),
        tick=tick,
        player_id="tg_1",
        player_doc=p,
        village_panel=panel,
        map_guidance=mg,
        stagnation_ticks=20,
    )
    assert pp["schema"] == "progress_pressure_v1"
    assert "PRESSURE_FIND_DUNGEON" in pp["reasons"]
