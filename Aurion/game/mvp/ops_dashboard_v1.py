from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def _safe_int(v: Any) -> int:
    try:
        return int(v or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0


def _sorted_str_list(xs: Any, *, limit: int) -> List[str]:
    if not isinstance(xs, list):
        return []
    out: List[str] = []
    for x in xs:
        if isinstance(x, str) and x:
            out.append(str(x))
    out.sort()
    return out[: int(limit)]


def write_ops_dashboard(
    workdir: str,
    *,
    world: Dict[str, Any],
    players: Dict[str, Any],
    villages: Dict[str, Any],
    wars_doc: Dict[str, Any],
    audit: Dict[str, Any],
) -> None:
    """Write a single deterministic ops dashboard snapshot.

    This is OPS-only output. It is not part of proof key_files.
    The file is safe to overwrite each tick.
    """
    wd = Path(str(workdir))
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)

    tick = _safe_int(world.get("tick"))
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    season_id = str((season or {}).get("season_id") or "S1")
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        stats = {}

    # Top alliances by season points
    sp = stats.get("season_points_by_alliance") if isinstance(stats.get("season_points_by_alliance"), dict) else {}
    if not isinstance(sp, dict):
        sp = {}
    top_alliances = sorted(
        [{"tag": str(k), "season_points": _safe_int(v)} for k, v in sp.items()],
        key=lambda r: (-_safe_int(r.get("season_points")), str(r.get("tag"))),
    )[:10]

    # Wars summary
    wars_map = wars_doc.get("wars") if isinstance(wars_doc.get("wars"), dict) else {}
    if not isinstance(wars_map, dict):
        wars_map = {}
    wars_active = 0
    wars_declared = 0
    for _, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(w, dict):
            continue
        st = str(w.get("status"))
        if st == "active":
            wars_active += 1
        elif st == "declared":
            wars_declared += 1

    # Players/villages counts
    pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    if not isinstance(pmap, dict):
        pmap = {}
    if not isinstance(vmap, dict):
        vmap = {}

    # Recent command rejects (if present)
    rejects = stats.get("commands_rejected_by_reason") if isinstance(stats.get("commands_rejected_by_reason"), dict) else {}
    if not isinstance(rejects, dict):
        rejects = {}
    top_rejects = sorted(
        [{"reason": str(k), "count": _safe_int(v)} for k, v in rejects.items()],
        key=lambda r: (-_safe_int(r.get("count")), str(r.get("reason"))),
    )[:10]

    # Simple invariant alarms (soft): caps/negative checks
    alarms: List[Dict[str, Any]] = []
    cap = _safe_int((world.get("params") or {}).get("resource_cap"))
    if cap > 0:
        for vid, vv in sorted(vmap.items(), key=lambda kv: str(kv[0])):
            if not isinstance(vv, dict):
                continue
            res = vv.get("resources") if isinstance(vv.get("resources"), dict) else {}
            if not isinstance(res, dict):
                continue
            for rk in ("wood", "clay", "iron", "food"):
                rv = _safe_int(res.get(rk))
                if rv < 0:
                    alarms.append({"kind": "resource_negative", "village_id": str(vid), "resource": str(rk), "value": int(rv)})
                if rv > cap:
                    alarms.append({"kind": "resource_over_cap", "village_id": str(vid), "resource": str(rk), "value": int(rv), "cap": int(cap)})
                if len(alarms) >= 50:
                    break
            if len(alarms) >= 50:
                break

    out = {
        "schema": "ops_dashboard_v1",
        "schema_version": 1,
        "tick": int(tick),
        "season_id": str(season_id),
        "counts": {
            "players_total": int(len(pmap)),
            "villages_total": int(len(vmap)),
            "wars_declared": int(wars_declared),
            "wars_active": int(wars_active),
        },
        "economy": {
            "sink_total": _safe_int(stats.get("sink_total")),
            "raid_net": _safe_int(stats.get("raid_net")),
            "market_tax_total": _safe_int(stats.get("market_tax_total")),
        },
        "pvp": {
            "raids_total": _safe_int(stats.get("raids_total")),
            "raid_success_total": _safe_int(stats.get("raid_success_total")),
            "battles_total": _safe_int(stats.get("battles_total")),
            "tiles_captured_total": _safe_int(stats.get("tiles_captured_total")),
        },
        "top_alliances": top_alliances,
        "top_rejects": top_rejects,
        "alarms": alarms,
        "audit": {
            "pre_state_sha256": str(audit.get("pre_state_sha256") or ""),
            "post_state_sha256": str(audit.get("post_state_sha256") or ""),
            "commands_applied": _sorted_str_list(audit.get("commands_applied"), limit=50),
            "events_applied": _sorted_str_list(audit.get("events_applied"), limit=50),
        },
    }

    s = json.dumps(out, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    (ops / "ops_dashboard.json").write_text(s + "\n", encoding="utf-8")
