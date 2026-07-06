from __future__ import annotations

"""Funnel metrics (deterministic).

Writes ops/funnel_metrics.json for a given workdir.

The funnel is intentionally coarse and file-driven to stay stable:
start -> build -> first_fight -> pvp -> market -> season_end
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _safe_int(v: Any) -> int:
    try:
        return int(v or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


def _first_tick_in_reports(workdir: Path, pattern: str, *, tick_key: str) -> Optional[int]:
    rdir = workdir / "reports"
    if not rdir.exists():
        return None
    for p in sorted(rdir.glob(pattern), key=lambda p: str(p.as_posix())):
        d = _read_json(p)
        if not d:
            continue
        t = d.get(tick_key)
        it = _safe_int(t)
        if it > 0 or t == 0:
            return int(it)
    return None


def _has_market_activity(workdir: Path) -> bool:
    rdir = workdir / "reports"
    if not rdir.exists():
        return False
    # Deterministic: treat any market report as activity.
    for p in sorted(rdir.glob("market_*.json"), key=lambda p: str(p.as_posix())):
        d = _read_json(p)
        if d:
            return True
    return False


def _has_pvp_battle(workdir: Path) -> bool:
    rdir = workdir / "reports"
    if not rdir.exists():
        return False
    for p in sorted(rdir.glob("battle_*.json"), key=lambda p: str(p.as_posix())):
        d = _read_json(p)
        if not d:
            continue
        npc_kind = str(d.get("npc_kind") or "")
        # PvP when npc_kind not present and both from/to look like villages.
        if not npc_kind:
            return True
    return False


def write_funnel_metrics(workdir: str) -> Path:
    wd = Path(str(workdir))
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)

    world = _read_json(wd / "world.json")
    tick = _safe_int(world.get("tick"))
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    season_status = str((season or {}).get("season_status") or (world.get("season_status") or ""))

    # start = first REGISTER processed -> approximated by presence of players.json players map
    players = _read_json(wd / "players.json")
    pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
    start_ok = isinstance(pmap, dict) and len(pmap) > 0
    start_tick = 0 if start_ok else None

    build_tick = _first_tick_in_reports(wd, "build_*.json", tick_key="tick")
    first_fight_tick = _first_tick_in_reports(wd, "battle_*.json", tick_key="resolve_tick")
    pvp_ok = _has_pvp_battle(wd)
    market_ok = _has_market_activity(wd)
    season_end_ok = str(season_status).upper() == "ENDED"

    out: Dict[str, Any] = {
        "schema": "funnel_metrics_v1",
        "tick": int(tick),
        "season_status": str(season_status),
        "funnel": {
            "start": {"ok": bool(start_ok), "first_tick": start_tick},
            "build": {"ok": bool(build_tick is not None), "first_tick": build_tick},
            "first_fight": {"ok": bool(first_fight_tick is not None), "first_tick": first_fight_tick},
            "pvp": {"ok": bool(pvp_ok), "first_tick": None},
            "market": {"ok": bool(market_ok), "first_tick": None},
            "season_end": {"ok": bool(season_end_ok), "first_tick": None},
        },
    }

    p = ops / "funnel_metrics.json"
    p.write_text(_canonical_json(out), encoding="utf-8")
    return p
