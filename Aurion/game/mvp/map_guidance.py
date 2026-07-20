"""Map Guidance SSOT (v1).

Goal: provide deterministic, server-authoritative strategic guidance for the map UI
without leaking unscanned POIs.

This module is READ-ONLY: it must not mutate SSOT.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from game.mvp.status_cli import _load_items_fungible_for_player
from game.mvp.world_config import load_world_config


class MapGuidanceContractError(RuntimeError):
    pass


@dataclass(frozen=True)
class _Target:
    kind: str
    x: int
    y: int
    reason_codes: Tuple[str, ...]


def _as_int(x: Any, *, default: int = 0) -> int:
    try:
        return int(x)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        return int(default)


def _parse_xy(obj: Any) -> Optional[Tuple[int, int]]:
    # Engine format first: tick_runner stores seen_tiles/scanned_tiles as
    # plain "x,y" strings. Until 2026-07-20 only the dict form parsed, so
    # guidance saw ZERO scanned tiles against every real world and the
    # "scanned dungeon" priority never fired (regression pin:
    # test_map_guidance_reads_engine_string_tile_format_v1).
    if isinstance(obj, str):
        parts = obj.split(",")
        if len(parts) != 2:
            return None
        try:
            return (int(parts[0].strip()), int(parts[1].strip()))
        except ValueError:
            return None
    if not isinstance(obj, dict):
        return None
    if "x" not in obj or "y" not in obj:
        return None
    x = _as_int(obj.get("x"), default=0)
    y = _as_int(obj.get("y"), default=0)
    return (int(x), int(y))


def _iter_xy_list(v: Any) -> Iterable[Tuple[int, int]]:
    if not isinstance(v, list):
        return []
    out: List[Tuple[int, int]] = []
    for it in v:
        xy = _parse_xy(it)
        if xy is not None:
            out.append(xy)
    out.sort(key=lambda t: (int(t[0]), int(t[1])))
    return out


def _manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


def _pick_nearest_tile(origin: Tuple[int, int], coords: Iterable[Tuple[int, int]]) -> Optional[Tuple[int, int]]:
    best: Optional[Tuple[int, int]] = None
    best_d: Optional[int] = None
    for xy in coords:
        d = _manhattan(origin, xy)
        if best is None:
            best = xy
            best_d = d
            continue
        assert best_d is not None
        if d < best_d or (d == best_d and (int(xy[0]), int(xy[1])) < (int(best[0]), int(best[1]))):
            best = xy
            best_d = d
    return best


def _pick_nearest_unexplored(
    *,
    origin: Tuple[int, int],
    seen: Set[Tuple[int, int]],
    max_radius: int,
    bounds: int,
) -> Optional[Tuple[int, int]]:
    ox, oy = int(origin[0]), int(origin[1])
    rmax = max(0, int(max_radius))
    b = max(1, int(bounds))

    for d in range(1, rmax + 1):
        ring: List[Tuple[int, int]] = []
        for dx in range(-d, d + 1):
            dy = d - abs(dx)
            for sgn in (-1, 1) if dy != 0 else (1,):
                x = ox + int(dx)
                y = oy + int(sgn) * int(dy)
                if abs(int(x)) > b or abs(int(y)) > b:
                    continue
                ring.append((int(x), int(y)))
        ring.sort(key=lambda t: (int(t[0]), int(t[1])))
        for xy in ring:
            if xy in seen:
                continue
            return xy
    return None


def compute_map_guidance_v1(
    *,
    workdir: str,
    player_id: str,
    player_doc: Dict[str, Any],
    world_seed: str,
    get_tile: Callable[[int, int], Dict[str, Any]],
    bounds: int = 50,
) -> Dict[str, Any]:
    """Compute deterministic map guidance.

    NO-LEAK rule:
      - We only consider POIs on scanned tiles.
      - We may recommend exploring an unscanned tile as kind="expedition" (public coordinate).

    Priority (fixed):
      1) quest target (if present and already seen)
      2) scanned dungeon (requires key if world config requires it)
      3) if player has a dungeon key but no scanned dungeon is available: explore nearest unexplored tile
      4) nearest unexplored tile
    """

    if not isinstance(player_doc, dict):
        raise MapGuidanceContractError("player_doc_invalid")

    pid = str(player_id)
    wd = Path(str(workdir))
    _ = str(world_seed)

    origin = (
        _as_int(player_doc.get("x"), default=0),
        _as_int(player_doc.get("y"), default=0),
    )

    scanned = set(_iter_xy_list(player_doc.get("scanned_tiles")))
    seen = set(_iter_xy_list(player_doc.get("seen_tiles")))
    if (origin[0], origin[1]) not in seen:
        seen.add((int(origin[0]), int(origin[1])))

    quest_xy = _parse_xy(player_doc.get("quest_target") or {})
    if quest_xy is not None and quest_xy in seen:
        if abs(int(quest_xy[0])) > int(bounds) or abs(int(quest_xy[1])) > int(bounds):
            raise MapGuidanceContractError("target_out_of_bounds")
        tgt = _Target(kind="poi", x=int(quest_xy[0]), y=int(quest_xy[1]), reason_codes=("GUIDE_QUEST_TARGET",))
        return {
            "schema": "map_guidance_v1",
            "recommended_target": {
                "kind": tgt.kind,
                "tile": {"x": int(tgt.x), "y": int(tgt.y)},
                "reason_codes": list(tgt.reason_codes),
            },
        }

    cfg = load_world_config(str(wd))
    pve = cfg.get("pve") if isinstance(cfg, dict) else None
    if not isinstance(pve, dict):
        pve = {}
    require_key = bool(pve.get("require_dungeon_key", False))

    keys = _load_items_fungible_for_player(wd, player_id=pid)
    has_dungeon_key = False
    for item_id, qty in sorted(keys.items(), key=lambda kv: str(kv[0])):
        if not isinstance(item_id, str):
            continue
        if "key/dungeon" in item_id and int(qty or 0) > 0:
            has_dungeon_key = True
            break

    dungeon_tiles: List[Tuple[int, int]] = []
    for (sx, sy) in sorted(scanned, key=lambda t: (int(t[0]), int(t[1]))):
        if abs(int(sx)) > int(bounds) or abs(int(sy)) > int(bounds):
            continue
        tile = get_tile(int(sx), int(sy))
        poi = tile.get("poi") if isinstance(tile, dict) else None
        if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
            dungeon_tiles.append((int(sx), int(sy)))

    best = _pick_nearest_tile(origin, dungeon_tiles)
    if best is not None:
        # Scanned dungeon exists. If the world does not require a key, always recommend it.
        # If the world requires a key, recommend it only for key holders; otherwise guide exploration to obtain a key.
        if (not require_key) or has_dungeon_key:
            # Keep reason codes stable and deterministic.
            rcs: List[str] = ["GUIDE_GO_DUNGEON_NOW"]
            if require_key:
                rcs.append("GUIDE_HAS_DUNGEON_KEY")
            tgt = _Target(kind="dungeon", x=int(best[0]), y=int(best[1]), reason_codes=tuple(sorted(rcs)))
            return {
                "schema": "map_guidance_v1",
                "recommended_target": {
                    "kind": tgt.kind,
                    "tile": {"x": int(tgt.x), "y": int(tgt.y)},
                    "reason_codes": list(tgt.reason_codes),
                },
            }

        # require_key=True and no key => explore to obtain one (no POI leaks beyond scanned dungeon existence).
        unexplored_for_key = _pick_nearest_unexplored(origin=origin, seen=seen, max_radius=12, bounds=int(bounds))
        if unexplored_for_key is not None:
            tgk = _Target(
                kind="expedition",
                x=int(unexplored_for_key[0]),
                y=int(unexplored_for_key[1]),
                reason_codes=("GUIDE_GET_KEY_FOR_DUNGEON",),
            )
            return {
                "schema": "map_guidance_v1",
                "recommended_target": {
                    "kind": tgk.kind,
                    "tile": {"x": int(tgk.x), "y": int(tgk.y)},
                    "reason_codes": list(tgk.reason_codes),
                },
            }

    # Key-holder guidance: if the world requires a key and the player has it, but no scanned dungeon
    # is available yet, guide exploration explicitly (no POI leaks).
    if require_key and has_dungeon_key:
        unexplored_key = _pick_nearest_unexplored(origin=origin, seen=seen, max_radius=12, bounds=int(bounds))
        if unexplored_key is not None:
            tgtk = _Target(
                kind="expedition",
                x=int(unexplored_key[0]),
                y=int(unexplored_key[1]),
                reason_codes=("GUIDE_FIND_DUNGEON_WITH_KEY",),
            )
            return {
                "schema": "map_guidance_v1",
                "recommended_target": {
                    "kind": tgtk.kind,
                    "tile": {"x": int(tgtk.x), "y": int(tgtk.y)},
                    "reason_codes": list(tgtk.reason_codes),
                },
            }

    unexplored = _pick_nearest_unexplored(origin=origin, seen=seen, max_radius=12, bounds=int(bounds))
    if unexplored is None:
        return {"schema": "map_guidance_v1", "recommended_target": None}

    tgt2 = _Target(kind="expedition", x=int(unexplored[0]), y=int(unexplored[1]), reason_codes=("GUIDE_NEAREST_UNEXPLORED",))
    return {
        "schema": "map_guidance_v1",
        "recommended_target": {
            "kind": tgt2.kind,
            "tile": {"x": int(tgt2.x), "y": int(tgt2.y)},
            "reason_codes": list(tgt2.reason_codes),
        },
    }


def apply_target_deck_map_guidance(
    map_guidance: Dict[str, Any],
    *,
    target_deck: List[Dict[str, Any]],
    first_combat_done: bool,
) -> Dict[str, Any]:
    """Point the map UI at the fog-safe combat target deck during the first NPC loop.

    Generic map guidance prefers dungeons / unexplored tiles — fine later, but new players need a
    visible arrow at the weak NPC camp (scout → raid), not a random fog tile.
    """
    if first_combat_done:
        return map_guidance if isinstance(map_guidance, dict) else {"schema": "map_guidance_v1", "recommended_target": None}
    top = next(
        (t for t in (target_deck or []) if isinstance(t, dict) and isinstance(t.get("tile"), dict)),
        None,
    )
    if not top:
        return map_guidance if isinstance(map_guidance, dict) else {"schema": "map_guidance_v1", "recommended_target": None}
    tile = top["tile"]
    ak = str(top.get("action_kind") or "scout")
    kind = str(top.get("kind") or "npc_camp")
    mg = dict(map_guidance) if isinstance(map_guidance, dict) else {}
    mg["schema"] = "map_guidance_v1"
    mg["recommended_target"] = {
        "kind": kind if kind != "rival_village" else "combat",
        "action_kind": ak,
        "tile": {"x": int(tile["x"]), "y": int(tile["y"])},
        "reason_codes": ["GUIDE_FIRST_COMBAT_TARGET"],
        "deck_id": top.get("id"),
        "headline": top.get("headline"),
        "risk": top.get("risk"),
    }
    return mg
