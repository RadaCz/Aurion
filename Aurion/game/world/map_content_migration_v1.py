"""Idempotent world stamp for additive tier-2 POI bridge (collision-aware)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from aurion_core.canonical_json import canonical_dumps
from game.persistence.workdir_persistence_v1 import get_workdir_lock, write_json_atomic
from game.world.map_generator_buckets import base_poi_at
from game.world.map_poi_anchors_v1 import (
    _manhattan_ring_points,
    _pick_t2_anchor,
    tier2_anchors_for_seed,
    tier3_anchor_coord,
)
from game.world.map_poi_resolver_v1 import (
    MIGRATION_KEY,
    KNOWN_T2_TEMPLATE_KEYS,
    KNOWN_T3_TEMPLATE_KEY,
    validate_tier2_anchors,
)

MIGRATION_VERSION = 2

_T2_SLOTS: Tuple[Tuple[str, str], ...] = (
    ("poi_t2_bandit_anchor", "bandit_camp_01"),
    ("poi_t2_shrine_anchor", "shrine_01"),
)


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _atomic_write_world_json(workdir: Path, world: Dict[str, Any]) -> None:
    write_json_atomic(workdir / "world.json", world)


def _occupied_coords(workdir: Path) -> Set[Tuple[int, int]]:
    out: Set[Tuple[int, int]] = set()
    vdoc = _read_json(workdir / "villages.json")
    for v in (vdoc.get("villages") or {}).values():
        if isinstance(v, dict):
            out.add((int(v.get("x") or 0), int(v.get("y") or 0)))
    odoc = _read_json(workdir / "occupied_tiles.json")
    occ = odoc.get("occupied") if isinstance(odoc.get("occupied"), dict) else {}
    for key in occ.keys():
        parts = str(key).split(",")
        if len(parts) == 2:
            try:
                out.add((int(parts[0]), int(parts[1])))
            except (TypeError, ValueError):
                continue
    owners = _read_json(workdir / "tiles.json").get("owners")
    if isinstance(owners, dict):
        for key in owners.keys():
            parts = str(key).split(",")
            if len(parts) == 2:
                try:
                    out.add((int(parts[0]), int(parts[1])))
                except (TypeError, ValueError):
                    continue
    return out


def _pinned_dungeon_coords(workdir: Path) -> Set[Tuple[int, int]]:
    out: Set[Tuple[int, int]] = set()
    rdoc = _read_json(workdir / "dungeon_runs.json")
    runs = rdoc.get("runs") if isinstance(rdoc.get("runs"), dict) else {}
    for run in runs.values():
        if not isinstance(run, dict):
            continue
        if str(run.get("status") or "") != "ACTIVE":
            continue
        out.add((int(run.get("x") or 0), int(run.get("y") or 0)))
    return out


def _ring_search_order(seed: int, tag: str, default: Tuple[int, int], ring: int) -> List[Tuple[int, int]]:
    pts = _manhattan_ring_points(ring)
    if default in pts:
        idx = pts.index(default)
        return pts[idx:] + pts[:idx]
    ordered: List[Tuple[int, int]] = []
    for attempt in range(len(pts)):
        hx = __import__("hashlib").sha256(f"{tag}|{int(seed)}|ring|{ring}|{attempt}".encode("utf-8")).hexdigest()
        pick = pts[int(hx[4:12], 16) % len(pts)]
        if pick not in ordered:
            ordered.append(pick)
    return ordered


def _is_valid_anchor_pos(
    seed: int,
    coord: Tuple[int, int],
    *,
    reserved: Set[Tuple[int, int]],
    occupied: Set[Tuple[int, int]],
    pinned: Set[Tuple[int, int]],
) -> bool:
    if coord == (0, 0):
        return False
    if coord in reserved and coord not in pinned:
        return False
    if coord in occupied and coord not in pinned:
        return False
    if base_poi_at(seed, coord[0], coord[1]) is not None and coord not in pinned:
        return False
    return True


def pick_t2_anchor_for_world(
    seed: int,
    tag: str,
    *,
    reserved: Set[Tuple[int, int]],
    occupied: Set[Tuple[int, int]],
    pinned: Set[Tuple[int, int]],
) -> Tuple[int, int]:
    seed_reserved: Set[Tuple[int, int]] = {tier3_anchor_coord(seed)}
    for c in reserved:
        if c not in pinned:
            seed_reserved.add(c)
    default = _pick_t2_anchor(seed, tag, seed_reserved)
    if default in pinned:
        return default
    if _is_valid_anchor_pos(seed, default, reserved=reserved, occupied=occupied, pinned=pinned):
        return default
    ring = abs(default[0]) + abs(default[1])
    for coord in _ring_search_order(seed, tag, default, ring):
        if _is_valid_anchor_pos(seed, coord, reserved=reserved, occupied=occupied, pinned=pinned):
            return coord
    raise RuntimeError(f"no collision-free tier-2 anchor for seed={seed} tag={tag}")


def _anchor_records_from_coords(
    anchors: List[Tuple[int, int, str]],
) -> List[Dict[str, Any]]:
    out = [
        {"x": int(x), "y": int(y), "template_key": str(key), "tier": 2}
        for x, y, key in anchors
    ]
    out.sort(key=lambda a: (int(a["y"]), int(a["x"]), str(a["template_key"])))
    return out


def compute_world_tier2_anchors(workdir: Path, seed: int) -> List[Dict[str, Any]]:
    occupied = _occupied_coords(workdir)
    pinned = _pinned_dungeon_coords(workdir)
    reserved: Set[Tuple[int, int]] = {tier3_anchor_coord(seed)} | pinned
    anchors: List[Tuple[int, int, str]] = []
    for tag, template_key in _T2_SLOTS:
        xy = pick_t2_anchor_for_world(seed, tag, reserved=reserved, occupied=occupied, pinned=pinned)
        reserved.add(xy)
        anchors.append((int(xy[0]), int(xy[1]), str(template_key)))
    return _anchor_records_from_coords(anchors)


def _upgrade_v1_tier2_anchors(workdir: Path, seed: int, existing: Dict[str, Any]) -> List[Dict[str, Any]]:
    """v1→v2: keep non-colliding v1 coords; relocate only colliding anchors."""
    occupied = _occupied_coords(workdir)
    pinned = _pinned_dungeon_coords(workdir)
    reserved: Set[Tuple[int, int]] = {tier3_anchor_coord(seed)} | pinned
    by_key: Dict[str, Tuple[int, int]] = {}
    raw = existing.get("tier2_anchors")
    if isinstance(raw, list):
        for rec in raw:
            if not isinstance(rec, dict):
                continue
            key = str(rec.get("template_key") or "")
            if key not in KNOWN_T2_TEMPLATE_KEYS:
                continue
            try:
                by_key[key] = (int(rec.get("x")), int(rec.get("y")))
            except (TypeError, ValueError):
                continue
    anchors: List[Tuple[int, int, str]] = []
    for tag, template_key in _T2_SLOTS:
        prior = by_key.get(template_key)
        if prior is None:
            xy = pick_t2_anchor_for_world(seed, tag, reserved=reserved, occupied=occupied, pinned=pinned)
        elif prior in pinned:
            xy = prior
        elif _is_valid_anchor_pos(seed, prior, reserved=reserved, occupied=occupied, pinned=pinned):
            xy = prior
        else:
            xy = pick_t2_anchor_for_world(seed, tag, reserved=reserved, occupied=occupied, pinned=pinned)
        reserved.add(xy)
        anchors.append((int(xy[0]), int(xy[1]), str(template_key)))
    return _anchor_records_from_coords(anchors)


def tier2_migration_stamp(seed: int, *, workdir: Path | None = None) -> Dict[str, Any]:
    if workdir is not None:
        tier2_anchors = compute_world_tier2_anchors(workdir, int(seed))
    else:
        tier2_anchors = _anchor_records_from_coords(list(tier2_anchors_for_seed(int(seed))))
    t3x, t3y = tier3_anchor_coord(int(seed))
    return {
        "version": int(MIGRATION_VERSION),
        "seed": int(seed),
        "tier3_anchor": {"x": int(t3x), "y": int(t3y), "template_key": KNOWN_T3_TEMPLATE_KEY, "tier": 3},
        "tier2_anchors": tier2_anchors,
    }


def _build_v2_stamp(world: Dict[str, Any], workdir: Path, seed: int) -> Dict[str, Any]:
    mig_root = world.get("map_content_migrations_v1")
    existing = mig_root.get(MIGRATION_KEY) if isinstance(mig_root, dict) else None
    if isinstance(existing, dict) and int(existing.get("version") or 0) == 1:
        tier2_anchors = _upgrade_v1_tier2_anchors(workdir, seed, existing)
    else:
        tier2_anchors = compute_world_tier2_anchors(workdir, seed)
    t3x, t3y = tier3_anchor_coord(seed)
    return {
        "version": int(MIGRATION_VERSION),
        "seed": int(seed),
        "tier3_anchor": {"x": int(t3x), "y": int(t3y), "template_key": KNOWN_T3_TEMPLATE_KEY, "tier": 3},
        "tier2_anchors": tier2_anchors,
    }


def validate_migration_stamp(stamp: Any) -> Tuple[bool, str]:
    if not isinstance(stamp, dict):
        return False, "stamp_not_object"
    try:
        version = int(stamp.get("version") or 0)
    except (TypeError, ValueError):
        return False, "invalid_version"
    if version < 1 or version > MIGRATION_VERSION:
        return False, "unknown_version"
    ok, _ = validate_tier2_anchors(stamp.get("tier2_anchors"))
    if not ok:
        return False, "invalid_tier2_anchors"
    t3 = stamp.get("tier3_anchor")
    if not isinstance(t3, dict):
        return False, "invalid_tier3_anchor"
    try:
        int(t3.get("x"))
        int(t3.get("y"))
    except (TypeError, ValueError):
        return False, "invalid_tier3_coords"
    if str(t3.get("template_key") or "") != KNOWN_T3_TEMPLATE_KEY:
        return False, "invalid_tier3_template"
    try:
        if int(t3.get("tier") or 0) != 3:
            return False, "invalid_tier3_tier"
    except (TypeError, ValueError):
        return False, "invalid_tier3_tier"
    return True, ""


def apply_tier2_bridge_migration(
    workdir: str,
    *,
    world: Dict[str, Any] | None = None,
    world_seed: int | None = None,
    persist: bool = True,
) -> bool:
    """Mutate world stamp in-memory; optional atomic persist under single-writer lock."""
    wd = Path(workdir)
    wp = wd / "world.json"
    if world is None:
        if not wp.exists():
            return False
        world = _read_json(wp)
    if not isinstance(world, dict):
        return False

    mig_root = world.get("map_content_migrations_v1")
    if not isinstance(mig_root, dict):
        mig_root = {}
    existing = mig_root.get(MIGRATION_KEY)
    if isinstance(existing, dict) and int(existing.get("version") or 0) >= MIGRATION_VERSION:
        ok, _ = validate_migration_stamp(existing)
        if ok:
            return True

    from game.world.map_generator import stable_seed_int

    seed = stable_seed_int(world_seed if world_seed is not None else world.get("seed") or 1)
    mig_root[MIGRATION_KEY] = _build_v2_stamp(world, wd, seed)
    world["map_content_migrations_v1"] = mig_root

    ok_new, reason = validate_migration_stamp(mig_root[MIGRATION_KEY])
    if not ok_new:
        raise ValueError(f"tier2_migration_stamp_invalid:{reason}")

    if persist:
        if not wp.exists():
            return False
        _atomic_write_world_json(wd, world)
    return False


def ensure_tier2_bridge_for_world(workdir: str, *, map_radius: int = 21) -> bool:
    """Migrate if needed and refresh ui/map_pois_v1.json in one write-side step."""
    wd = Path(workdir)
    wp = wd / "world.json"
    if not wp.exists():
        return False
    with get_workdir_lock(workdir):
        world = _read_json(wp)
        from game.world.map_generator import stable_seed_int

        seed = stable_seed_int(world.get("seed") or 1)
        already = apply_tier2_bridge_migration(workdir, world=world, world_seed=seed, persist=True)
        if already:
            return True
        from game.mvp.ui_map_pois_v1 import write_map_pois

        write_map_pois(workdir, world_seed=seed, map_radius=int(map_radius), world=world)
    return False
