"""World-aware POI resolver — single authority for seed defaults and migration anchors."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from game.world.map_generator import stable_seed_int
from game.world.map_generator_buckets import base_poi_at
from game.world.map_poi_anchors_v1 import (
    _dungeon_poi,
    tier1_bonus_anchors_for_seed,
    tier2_anchors_for_seed,
    tier3_anchor_coord,
)

MIGRATION_KEY = "tier2_bridge"
KNOWN_T2_TEMPLATE_KEYS = frozenset({"bandit_camp_01", "shrine_01"})
KNOWN_T3_TEMPLATE_KEY = "cave_01"


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _parse_anchor_rec(rec: Any) -> Optional[Tuple[int, int, str]]:
    if not isinstance(rec, dict):
        return None
    try:
        x = int(rec.get("x"))
        y = int(rec.get("y"))
    except (TypeError, ValueError):
        return None
    key = str(rec.get("template_key") or "").strip()
    if not key:
        return None
    tier_raw = rec.get("tier")
    if tier_raw is not None:
        try:
            if int(tier_raw) != 2:
                return None
        except (TypeError, ValueError):
            return None
    if key not in KNOWN_T2_TEMPLATE_KEYS:
        return None
    return int(x), int(y), key


def validate_tier2_anchors(raw: Any) -> Tuple[bool, Tuple[Tuple[int, int, str], ...]]:
    """Return (valid, anchors)."""
    if not isinstance(raw, list) or not raw:
        return False, ()
    parsed: List[Tuple[int, int, str]] = []
    seen_keys: set[str] = set()
    seen_coords: set[Tuple[int, int]] = set()
    for rec in raw:
        item = _parse_anchor_rec(rec)
        if item is None:
            return False, ()
        x, y, key = item
        if key in seen_keys or (x, y) in seen_coords:
            return False, ()
        seen_keys.add(key)
        seen_coords.add((x, y))
        parsed.append(item)
    if seen_keys != set(KNOWN_T2_TEMPLATE_KEYS):
        return False, ()
    parsed.sort(key=lambda a: (a[1], a[0], a[2]))
    return True, tuple(parsed)


def _partial_t2_anchors(raw: Any) -> Tuple[Tuple[int, int, str], ...]:
    """Best-effort parse without inventing seed-default coordinates."""
    if not isinstance(raw, list):
        return ()
    parsed: List[Tuple[int, int, str]] = []
    seen_keys: set[str] = set()
    seen_coords: set[Tuple[int, int]] = set()
    for rec in raw:
        item = _parse_anchor_rec(rec)
        if item is None:
            continue
        x, y, key = item
        if key in seen_keys or (x, y) in seen_coords:
            continue
        seen_keys.add(key)
        seen_coords.add((x, y))
        parsed.append(item)
    parsed.sort(key=lambda a: (a[1], a[0], a[2]))
    return tuple(parsed)


def tier2_anchors_from_world(world: Dict[str, Any], *, seed: int) -> Tuple[Tuple[int, int, str], ...]:
    mig = world.get("map_content_migrations_v1")
    if not isinstance(mig, dict):
        return tier2_anchors_for_seed(int(seed))
    stamp = mig.get(MIGRATION_KEY)
    if not isinstance(stamp, dict):
        return tier2_anchors_for_seed(int(seed))
    try:
        version = int(stamp.get("version") or 0)
    except (TypeError, ValueError):
        version = 0
    ok, anchors = validate_tier2_anchors(stamp.get("tier2_anchors"))
    if ok:
        return anchors
    if version >= 2:
        return _partial_t2_anchors(stamp.get("tier2_anchors"))
    return tier2_anchors_for_seed(int(seed))


def stamp_is_degraded(world: Dict[str, Any]) -> bool:
    mig = world.get("map_content_migrations_v1")
    if not isinstance(mig, dict):
        return False
    stamp = mig.get(MIGRATION_KEY)
    if not isinstance(stamp, dict):
        return False
    try:
        version = int(stamp.get("version") or 0)
    except (TypeError, ValueError):
        return False
    if version < 2:
        return False
    ok, _ = validate_tier2_anchors(stamp.get("tier2_anchors"))
    return not ok


@dataclass(frozen=True)
class PoiResolverContext:
    """Immutable POI overlay for one request/tick/map projection."""

    seed: int
    tier2_anchors: Tuple[Tuple[int, int, str], ...]
    tier3_coord: Tuple[int, int]
    tier1_bonus_anchors: Tuple[Tuple[int, int, str], ...] = ()
    stamp_degraded: bool = False

    @classmethod
    def seed_only(cls, seed: object) -> PoiResolverContext:
        s = stable_seed_int(seed)
        return cls(
            s,
            tier2_anchors_for_seed(s),
            tier3_anchor_coord(s),
            tier1_bonus_anchors=tier1_bonus_anchors_for_seed(s),
        )

    @classmethod
    def from_world(cls, world: Dict[str, Any]) -> PoiResolverContext:
        seed = stable_seed_int(world.get("seed") or 1)
        return cls(
            seed,
            tier2_anchors_from_world(world, seed=seed),
            tier3_anchor_coord(seed),
            tier1_bonus_anchors=tier1_bonus_anchors_for_seed(seed),
            stamp_degraded=stamp_is_degraded(world),
        )

    @classmethod
    def from_workdir(cls, workdir: str) -> PoiResolverContext:
        wp = Path(workdir) / "world.json"
        if not wp.exists():
            return cls.seed_only(1)
        return cls.from_world(_read_json(wp))

    def resolve_at(self, x: int, y: int) -> Dict[str, Any] | None:
        tx, ty = int(x), int(y)
        t3x, t3y = self.tier3_coord
        if tx == int(t3x) and ty == int(t3y):
            return _dungeon_poi(KNOWN_T3_TEMPLATE_KEY)
        for ax, ay, key in self.tier2_anchors:
            if tx == int(ax) and ty == int(ay) and key:
                return _dungeon_poi(key)
        # Phase-E density: T1 satellite anchors overlay near start.
        # Applied AFTER T2/T3 so a coincident T2/T3 anchor still wins;
        # applied BEFORE base_poi_at so an anchor slot never yields a
        # random POI (the bonus picker already skipped tiles where
        # base_poi_at emits, but this ordering is the safety net).
        for ax, ay, key in self.tier1_bonus_anchors:
            if tx == int(ax) and ty == int(ay) and key:
                return _dungeon_poi(key)
        return base_poi_at(self.seed, tx, ty)


def load_persisted_tier2_anchors(workdir: str | None) -> Optional[List[Tuple[int, int, str]]]:
    if not workdir:
        return None
    ctx = PoiResolverContext.from_workdir(workdir)
    seed_default = tier2_anchors_for_seed(ctx.seed)
    if ctx.tier2_anchors == seed_default:
        wp = Path(workdir) / "world.json"
        if not wp.exists():
            return None
        world = _read_json(wp)
        mig = world.get("map_content_migrations_v1")
        if not isinstance(mig, dict):
            return None
        stamp = mig.get(MIGRATION_KEY)
        if not isinstance(stamp, dict):
            return None
        ok, _ = validate_tier2_anchors(stamp.get("tier2_anchors"))
        if not ok:
            return None
    return list(ctx.tier2_anchors)


def tier2_anchors_for_context(*, seed: int, workdir: str | None = None) -> Tuple[Tuple[int, int, str], ...]:
    if workdir:
        return PoiResolverContext.from_workdir(workdir).tier2_anchors
    return tier2_anchors_for_seed(int(seed))


def resolve_poi_at(
    seed: object,
    x: int,
    y: int,
    *,
    workdir: str | None = None,
    context: PoiResolverContext | None = None,
) -> Dict[str, Any] | None:
    if context is not None:
        return context.resolve_at(x, y)
    if workdir:
        return PoiResolverContext.from_workdir(workdir).resolve_at(x, y)
    return PoiResolverContext.seed_only(seed).resolve_at(x, y)
