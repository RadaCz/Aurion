import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.map_guidance import compute_map_guidance_v1
from game.mvp.world_config import load_world_config, save_world_config
from game.world.map_generator import get_tile


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def _find_scanned_dungeon(seed: str) -> tuple[int, int]:
    # Deterministically find a dungeon POI in a small window.
    for y in range(-10, 11):
        for x in range(-10, 11):
            t = get_tile(int(x), int(y), str(seed))
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
                return (int(x), int(y))
    raise AssertionError("No dungeon found in [-10,10] window")


def test_map_guidance_no_leak_unscanned_prefers_expedition(tmp_path: Path) -> None:
    wd = tmp_path
    seed_demo(str(wd))
    meta = _read_json(wd / "world_meta.json")
    seed = str(meta.get("world_seed", "1"))

    players = _read_json(wd / "players.json")
    ps = players.get("players") if isinstance(players, dict) else None
    assert isinstance(ps, dict)
    p = ps["tg_1"]
    assert isinstance(p, dict)
    p["seen_tiles"] = [{"x": 0, "y": 0}]
    p["scanned_tiles"] = []
    _write_json(wd / "players.json", players)

    mg = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    assert mg["schema"] == "map_guidance_v1"
    rt = mg["recommended_target"]
    assert rt is not None
    assert rt["kind"] == "expedition"


def test_map_guidance_requires_key_for_dungeon(tmp_path: Path) -> None:
    wd = tmp_path
    seed_demo(str(wd))
    meta = _read_json(wd / "world_meta.json")
    seed = str(meta.get("world_seed", "1"))

    # Require dungeon key in config.
    cfg = load_world_config(str(wd))
    pve = cfg.get("pve") if isinstance(cfg, dict) else None
    if not isinstance(pve, dict):
        pve = {}
        cfg["pve"] = pve
    pve["require_dungeon_key"] = True
    save_world_config(str(wd), cfg)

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

    # No keys in items.json.
    _write_json(wd / "items.json", {"schema": "items_v1", "players": {}})

    mg = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    rt = mg["recommended_target"]
    assert rt is not None
    assert rt["kind"] == "expedition"
    rcs = rt.get("reason_codes")
    assert isinstance(rcs, list)
    assert "GUIDE_GET_KEY_FOR_DUNGEON" in set([str(x) for x in rcs])


def test_map_guidance_key_holder_without_scanned_dungeon_guides_explore_v1(tmp_path: Path) -> None:
    wd = tmp_path
    seed_demo(str(wd))
    meta = _read_json(wd / "world_meta.json")
    seed = str(meta.get("world_seed", "1"))

    # Require dungeon key in config.
    cfg = load_world_config(str(wd))
    pve = cfg.get("pve") if isinstance(cfg, dict) else None
    if not isinstance(pve, dict):
        pve = {}
        cfg["pve"] = pve
    pve["require_dungeon_key"] = True
    save_world_config(str(wd), cfg)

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

    # Provide a dungeon key, but no scanned dungeon exists yet.
    _write_json(wd / "items.json", {"schema": "items_v1", "players": {"tg_1": {"fungible": {"key/dungeon_t3": 1}}}})

    mg = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    assert mg["schema"] == "map_guidance_v1"
    rt = mg["recommended_target"]
    assert rt is not None
    assert rt["kind"] == "expedition"
    rcs = rt.get("reason_codes")
    assert isinstance(rcs, list)
    assert "GUIDE_FIND_DUNGEON_WITH_KEY" in set([str(x) for x in rcs])


def test_map_guidance_key_holder_with_scanned_dungeon_guides_dungeon_v1(tmp_path: Path) -> None:
    wd = tmp_path
    seed_demo(str(wd))
    meta = _read_json(wd / "world_meta.json")
    seed = str(meta.get("world_seed", "1"))

    # Require dungeon key in config.
    cfg = load_world_config(str(wd))
    pve = cfg.get("pve") if isinstance(cfg, dict) else None
    if not isinstance(pve, dict):
        pve = {}
        cfg["pve"] = pve
    pve["require_dungeon_key"] = True
    save_world_config(str(wd), cfg)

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

    # Provide a dungeon key and a scanned dungeon exists.
    _write_json(wd / "items.json", {"schema": "items_v1", "players": {"tg_1": {"fungible": {"key/dungeon_t3": 1}}}})

    mg = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    assert mg["schema"] == "map_guidance_v1"
    rt = mg["recommended_target"]
    assert rt is not None
    assert rt["kind"] == "dungeon"
    rcs = rt.get("reason_codes")
    assert isinstance(rcs, list)
    assert "GUIDE_GO_DUNGEON_NOW" in set([str(x) for x in rcs])


def test_map_guidance_prefers_quest_over_dungeon(tmp_path: Path) -> None:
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
    p["seen_tiles"] = [{"x": 0, "y": 0}, {"x": dx, "y": dy}, {"x": 1, "y": 0}]
    p["scanned_tiles"] = [{"x": dx, "y": dy}]
    p["quest_target"] = {"x": 1, "y": 0}
    _write_json(wd / "players.json", players)

    # Provide a dungeon key so dungeon would be eligible.
    _write_json(
        wd / "items.json",
        {"schema": "items_v1", "players": {"tg_1": {"fungible": {"key/dungeon_t2": 1}}}},
    )

    mg = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    rt = mg["recommended_target"]
    assert rt is not None
    assert rt["kind"] == "poi"
    assert rt["tile"] == {"x": 1, "y": 0}


def test_map_guidance_deterministic(tmp_path: Path) -> None:
    wd = tmp_path
    seed_demo(str(wd))
    meta = _read_json(wd / "world_meta.json")
    seed = str(meta.get("world_seed", "1"))

    players = _read_json(wd / "players.json")
    ps = players.get("players") if isinstance(players, dict) else None
    assert isinstance(ps, dict)
    p = ps["tg_1"]
    assert isinstance(p, dict)
    p["seen_tiles"] = [{"x": 0, "y": 0}]
    p["scanned_tiles"] = []
    _write_json(wd / "players.json", players)

    mg1 = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    mg2 = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    assert mg1 == mg2


def test_map_guidance_reads_engine_string_tile_format_v1(tmp_path: Path) -> None:
    """REGRESSION (2026-07-20): the engine stores seen_tiles/scanned_tiles as
    "x,y" STRINGS (tick_runner SCAN_AREA), but _parse_xy only accepted dicts —
    so against every REAL world, guidance saw zero scanned tiles and the whole
    "scanned dungeon" priority was dead code. The sibling tests above pass
    because they feed [{"x": ..}] dicts the engine never writes (named
    mistake 13). This pin uses the stored format verbatim."""
    wd = tmp_path
    seed_demo(str(wd))
    meta = _read_json(wd / "world_meta.json")
    seed = str(meta.get("world_seed", "1"))

    dx, dy = _find_scanned_dungeon(seed)

    players = _read_json(wd / "players.json")
    p = players["players"]["tg_1"]
    p["x"] = 0
    p["y"] = 0
    # The ENGINE format: plain "x,y" strings, exactly as tick_runner writes them.
    p["seen_tiles"] = ["0,0", f"{dx},{dy}"]
    p["scanned_tiles"] = [f"{dx},{dy}"]
    _write_json(wd / "players.json", players)

    # Key holder + require_key world: the scanned dungeon must win.
    cfg = load_world_config(str(wd))
    pve = cfg.get("pve") if isinstance(cfg, dict) else None
    if not isinstance(pve, dict):
        pve = {}
        cfg["pve"] = pve
    pve["require_dungeon_key"] = True
    save_world_config(str(wd), cfg)
    _write_json(wd / "items.json", {
        "schema": "items_v1",
        "players": {"tg_1": {"fungible": {"key/dungeon_t1": 1}}},
    })

    mg = compute_map_guidance_v1(
        workdir=str(wd),
        player_id="tg_1",
        player_doc=p,
        world_seed=seed,
        get_tile=lambda x, y: get_tile(int(x), int(y), seed),
        bounds=50,
    )
    rt = mg["recommended_target"]
    assert rt is not None, "guidance returned nothing for a scanned dungeon + key"
    assert rt["kind"] == "dungeon", (
        f"a SCANNED dungeon (engine string format) with a key in hand must be "
        f"recommended; got {rt!r}"
    )
    assert rt["tile"] == {"x": dx, "y": dy}
