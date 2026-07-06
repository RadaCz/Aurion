"""Deterministic world events v1 (optional).

Feature gate: world.params.world_events_enabled (0/1).
Selection: event_id = sha256(f"{season_id}:{bucket}") % N, where bucket=tick//cycle_ticks.

Season Event Calendar (snapshot):

- Optional second gate: world.params.world_events_calendar_enabled (0/1).
- When enabled, the active event is derived from a season-start snapshot stored in
  world.season.event_calendar_v1, making mid-season parameter changes unable to
  affect the currently running season.
"""

from __future__ import annotations

from hashlib import sha256
from typing import Any, Dict, List, Optional, Tuple


# Catalog is intentionally small and hard-coded.
# Values are in basis points (bp) where 10000 = 1.0x.
_EVENTS: List[Dict[str, Any]] = [
    {
        "event_id": "BLOOD_MOON",
        "name": "Blood Moon",
        "capture_points_mult_bp": 20000,
        "raid_loot_eff_bonus_bp": 0,
        "raid_sink_mult_bp": 10000,
    },
    {
        "event_id": "HARVEST_FEST",
        "name": "Harvest Fest",
        "capture_points_mult_bp": 10000,
        "raid_loot_eff_bonus_bp": 500,
        "raid_sink_mult_bp": 10000,
    },
    {
        "event_id": "SHADOW_MARKET",
        "name": "Shadow Market",
        "capture_points_mult_bp": 10000,
        "raid_loot_eff_bonus_bp": 0,
        "raid_sink_mult_bp": 7000,
    },
    {
        "event_id": "FORTRESS_WEEK",
        "name": "Fortress Week",
        "capture_points_mult_bp": 10000,
        "raid_loot_eff_bonus_bp": 0,
        "raid_sink_mult_bp": 13000,
    },
]


def events_catalog() -> List[Dict[str, Any]]:
    """Return a deep-ish copy safe for JSON export."""
    return [dict(e) for e in _EVENTS]


def known_event_ids() -> List[str]:
    return [str(e.get("event_id")) for e in _EVENTS if isinstance(e.get("event_id"), str) and e.get("event_id")]


def _as_int(v: Any, default: int) -> int:
    try:
        return int(v)
    except (TypeError, ValueError, OSError):
        return int(default)


def _enabled(world: Dict[str, Any]) -> bool:
    params = world.get("params")
    if not isinstance(params, dict):
        return False
    return _as_int(params.get("world_events_enabled"), 0) == 1


def _cycle_ticks(world: Dict[str, Any]) -> int:
    params = world.get("params")
    if not isinstance(params, dict):
        return 0
    ct = _as_int(params.get("world_events_cycle_ticks"), 0)
    return int(ct) if ct > 0 else 0


def _calendar_enabled(world: Dict[str, Any]) -> bool:
    params = world.get("params")
    if not isinstance(params, dict):
        return False
    return _as_int(params.get("world_events_calendar_enabled"), 0) == 1


def _allowed_ids(world: Dict[str, Any]) -> Optional[set[str]]:
    params = world.get("params")
    if not isinstance(params, dict):
        return None
    v = params.get("world_events_allowed_ids")
    if not isinstance(v, list):
        return None
    ids: set[str] = set()
    for it in v:
        if isinstance(it, str) and it:
            ids.add(str(it))
    return ids if ids else None


def _window_offsets(world: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    params = world.get("params")
    if not isinstance(params, dict):
        return None
    if ("world_events_window_start_offset_ticks" not in params) and ("world_events_window_end_offset_ticks" not in params):
        return None
    s = _as_int(params.get("world_events_window_start_offset_ticks"), 0)
    e = _as_int(params.get("world_events_window_end_offset_ticks"), 0)
    if int(e) < int(s):
        return None
    return (int(s), int(e))


def _season_start_tick(world: Dict[str, Any]) -> int:
    season = world.get("season")
    if isinstance(season, dict):
        st = season.get("start_tick")
        if isinstance(st, int) and not isinstance(st, bool) and int(st) >= 0:
            return int(st)
    return 0


def effective_catalog(world: Dict[str, Any]) -> List[Dict[str, Any]]:
    allow = _allowed_ids(world)
    if allow is None:
        return events_catalog()
    out: List[Dict[str, Any]] = []
    for e in _EVENTS:
        eid = e.get("event_id")
        if isinstance(eid, str) and eid in allow:
            out.append(dict(e))
    return out


def _season_id(world: Dict[str, Any]) -> str:
    season = world.get("season")
    if isinstance(season, dict):
        sid = season.get("season_id")
        if isinstance(sid, str) and sid:
            return sid
    return "S1"


def _calendar_enabled(world: Dict[str, Any]) -> bool:
    params = world.get("params")
    if not isinstance(params, dict):
        return False
    return _as_int(params.get("world_events_calendar_enabled"), 0) == 1


def _season_length_ticks(world: Dict[str, Any]) -> int:
    season = world.get("season")
    if isinstance(season, dict):
        lt = season.get("length_ticks")
        if isinstance(lt, int) and not isinstance(lt, bool) and int(lt) > 0:
            return int(lt)
    return 0


def get_event_calendar(world: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Return the stored season event calendar snapshot, if present."""
    season = world.get("season")
    if not isinstance(season, dict):
        return None
    cal = season.get("event_calendar_v1")
    if not isinstance(cal, dict):
        return None
    if str(cal.get("schema")) != "event_calendar_v1":
        return None
    return cal


def build_event_calendar_v1(world: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Build a deterministic season event calendar snapshot.

    Returns a dict to be stored under world.season.event_calendar_v1.
    Returns None when events/cycle/catalog are not usable.
    """
    if not _enabled(world):
        return None
    cycle = _cycle_ticks(world)
    if cycle <= 0:
        return None
    season_len = _season_length_ticks(world)
    if season_len <= 0:
        return None

    st = _season_start_tick(world)
    season_end_tick = int(st) + int(season_len) - 1

    window = _window_offsets(world)
    win_start = int(st)
    win_end = int(season_end_tick)
    if window is not None:
        win_start = int(st) + int(window[0])
        win_end = int(st) + int(window[1])
        # clamp to season range
        if win_start < int(st):
            win_start = int(st)
        if win_end > int(season_end_tick):
            win_end = int(season_end_tick)
        if win_end < win_start:
            return None

    catalog = effective_catalog(world)
    n = len(catalog)
    if n <= 0:
        return None

    first_bucket = int(win_start) // int(cycle)
    last_bucket = int(win_end) // int(cycle)
    if last_bucket < first_bucket:
        return None
    count = int(last_bucket) - int(first_bucket) + 1

    sid = _season_id(world)
    event_ids: List[str] = []
    for i in range(int(count)):
        b = int(first_bucket) + int(i)
        idx = _pick_event_index(sid, b, n)
        eid = catalog[int(idx)].get("event_id")
        if not isinstance(eid, str) or not eid:
            # catalog must be valid; fail-closed
            return None
        event_ids.append(str(eid))

    allow = _allowed_ids(world)
    allow_sorted = sorted(list(allow)) if isinstance(allow, set) else [e["event_id"] for e in catalog]
    allow_sorted = [str(x) for x in allow_sorted if isinstance(x, str) and x]

    return {
        "schema": "event_calendar_v1",
        "schema_version": 1,
        "season_id": str(sid),
        "cycle_ticks": int(cycle),
        "window_start_tick": int(win_start),
        "window_end_tick": int(win_end),
        "first_bucket": int(first_bucket),
        "event_ids": list(event_ids),
        "allowed_ids": list(sorted(set(allow_sorted))),
    }


def _pick_event_index(season_id: str, bucket: int, n: int) -> int:
    h = sha256(f"{season_id}:{int(bucket)}".encode("utf-8")).digest()
    x = int.from_bytes(h[:4], "big", signed=False)
    return int(x % int(n))


def get_active_event(world: Dict[str, Any], *, tick: int) -> Optional[Dict[str, Any]]:
    """Return active event descriptor, or None if disabled."""
    if not _enabled(world):
        return None

    # Calendar snapshot overrides live params for the duration of this season.
    if _calendar_enabled(world):
        cal = get_event_calendar(world)
        if isinstance(cal, dict) and str(cal.get("season_id")) == _season_id(world):
            cycle = _as_int(cal.get("cycle_ticks"), 0)
            if cycle > 0:
                bucket = int(tick) // int(cycle)
                fb = _as_int(cal.get("first_bucket"), 0)
                evs = cal.get("event_ids")
                if isinstance(evs, list) and bucket >= int(fb):
                    idx0 = int(bucket) - int(fb)
                    if 0 <= int(idx0) < len(evs):
                        eid = evs[int(idx0)]
                        if isinstance(eid, str) and eid:
                            # Build full descriptor from master catalog.
                            master = {str(e["event_id"]): dict(e) for e in _EVENTS if isinstance(e.get("event_id"), str) and e.get("event_id")}
                            base = master.get(str(eid))
                            if isinstance(base, dict):
                                ev = dict(base)
                                ev["bucket"] = int(bucket)
                                ev["start_tick"] = int(bucket) * int(cycle)
                                ev["end_tick"] = int(ev["start_tick"]) + int(cycle) - 1
                                return ev
            # Calendar mode: out-of-range => no event. No fallback to live params.
            return None

    # Live (non-snapshot) mode.
    cycle = _cycle_ticks(world)
    if cycle <= 0:
        return None
    window = _window_offsets(world)
    if window is not None:
        st = _season_start_tick(world)
        season_off = int(tick) - int(st)
        if season_off < int(window[0]) or season_off > int(window[1]):
            return None

    catalog = effective_catalog(world)
    n = len(catalog)
    if n <= 0:
        return None
    bucket = int(tick) // int(cycle)
    idx = _pick_event_index(_season_id(world), bucket, n)
    ev = dict(catalog[int(idx)])
    ev["bucket"] = int(bucket)
    ev["start_tick"] = int(bucket) * int(cycle)
    ev["end_tick"] = int(ev["start_tick"]) + int(cycle) - 1
    return ev


def capture_points_mult_bp(world: Dict[str, Any], *, tick: int) -> int:
    ev = get_active_event(world, tick=int(tick))
    if not isinstance(ev, dict):
        return 10000
    return _as_int(ev.get("capture_points_mult_bp"), 10000)


def raid_sink_mult_bp(world: Dict[str, Any], *, tick: int) -> int:
    ev = get_active_event(world, tick=int(tick))
    if not isinstance(ev, dict):
        return 10000
    return _as_int(ev.get("raid_sink_mult_bp"), 10000)


def raid_loot_eff_bonus_bp(world: Dict[str, Any], *, tick: int) -> int:
    ev = get_active_event(world, tick=int(tick))
    if not isinstance(ev, dict):
        return 0
    return _as_int(ev.get("raid_loot_eff_bonus_bp"), 0)
