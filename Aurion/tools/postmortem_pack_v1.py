from __future__ import annotations

"""Postmortem pack (deterministic).

Writes ops/postmortem.json for a given workdir.

Design:
- Deterministic: sorted scans, no wall-clock.
- Safe: best-effort parsing; missing files -> zeros/empty.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple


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


def _list_reports(workdir: Path) -> List[str]:
    rdir = workdir / "reports"
    if not rdir.exists():
        return []
    return [p.name for p in sorted(rdir.glob("*.json"), key=lambda p: str(p.as_posix()))]


def _battle_stats(workdir: Path) -> Tuple[int, float, float, int]:
    """Return (battles_total, attacker_winrate, avg_loot_total, replays_total)."""
    rdir = workdir / "reports"
    if not rdir.exists():
        return 0, 0.0, 0.0, 0
    battle_files = sorted(rdir.glob("battle_*.json"), key=lambda p: str(p.as_posix()))
    battles = 0
    attacker_wins = 0
    loot_sum = 0
    loot_cnt = 0
    replays = 0
    for p in battle_files:
        d = _read_json(p)
        if not d:
            continue
        battles += 1
        if str(d.get("winner") or "").upper() == "ATTACKER":
            attacker_wins += 1
        loot = d.get("loot") if isinstance(d.get("loot"), dict) else {}
        if isinstance(loot, dict):
            loot_sum += sum(_safe_int(v) for v in loot.values())
            loot_cnt += 1
        rr = d.get("replay_ref") if isinstance(d.get("replay_ref"), dict) else {}
        rpath = str((rr or {}).get("path") or "")
        if rpath.startswith("replays/"):
            replays += 1
    winrate = float(attacker_wins) / float(battles) if battles > 0 else 0.0
    avg_loot = float(loot_sum) / float(loot_cnt) if loot_cnt > 0 else 0.0
    return battles, winrate, avg_loot, replays


def write_postmortem(workdir: str, *, run_kind: str) -> Path:
    wd = Path(str(workdir))
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)

    world = _read_json(wd / "world.json")
    tick = _safe_int(world.get("tick"))
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        stats = {}

    battles_total, attacker_winrate, avg_loot_total, replays_total = _battle_stats(wd)

    rejects = stats.get("commands_rejected_by_reason") if isinstance(stats.get("commands_rejected_by_reason"), dict) else {}
    if not isinstance(rejects, dict):
        rejects = {}
    rejects_hist = {
        str(k): _safe_int(v) for k, v in sorted(rejects.items(), key=lambda kv: str(kv[0]))
    }

    cap = _safe_int((world.get("params") or {}).get("resource_cap"))
    overflow_count = 0
    starvation_count = 0
    villages = _read_json(wd / "villages.json")
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    if isinstance(vmap, dict) and cap > 0:
        for _vid, vv in sorted(vmap.items(), key=lambda kv: str(kv[0])):
            if not isinstance(vv, dict):
                continue
            res = vv.get("resources") if isinstance(vv.get("resources"), dict) else {}
            if not isinstance(res, dict):
                continue
            if _safe_int(res.get("food")) <= 0:
                starvation_count += 1
            for rk in ("wood", "clay", "iron", "food"):
                if _safe_int(res.get(rk)) > cap:
                    overflow_count += 1
                    break

    # "Last" artifacts are deterministic by filename ordering.
    report_files = _list_reports(wd)
    last_reports = report_files[-10:]
    # Last replay ids from battle reports (deterministic scan)
    last_replays: List[str] = []
    rdir = wd / "reports"
    if rdir.exists():
        for p in sorted(rdir.glob("battle_*.json"), key=lambda p: str(p.as_posix())):
            d = _read_json(p)
            rr = d.get("replay_ref") if isinstance(d.get("replay_ref"), dict) else {}
            rpath = str((rr or {}).get("path") or "")
            if rpath.startswith("replays/"):
                rid = rpath.split("/", 1)[1]
                last_replays.append(str(rid))
    last_replays = last_replays[-10:]

    out: Dict[str, Any] = {
        "schema": "postmortem_v1",
        "run_kind": str(run_kind),
        "tick": int(tick),
        "ticks_run": int(tick),
        "battles_total": int(battles_total),
        "attacker_winrate": float(attacker_winrate),
        "avg_loot_total": float(avg_loot_total),
        "replays_total": int(replays_total),
        "rejected_histogram": rejects_hist,
        "overflow_count": int(overflow_count),
        "starvation_count": int(starvation_count),
        "last_reports": list(last_reports),
        "last_replay_ids": list(last_replays),
    }

    p = ops / "postmortem.json"
    p.write_text(_canonical_json(out), encoding="utf-8")
    return p
