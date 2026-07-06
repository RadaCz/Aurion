"""Progression Guard v1: SSOT for daily/weekly caps and anti-grind telemetry.

Read-only enforcement: system tracks and signals, but does not hard-block actions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from game.mvp.activity import _activity_path
from game.mvp.metrics import day_id_from_tick, day_len_ticks, week_id_from_tick, week_len_ticks, _write_json_atomic
from game.mvp.world_config import load_world_config


def _load_tail_lines(p: Path, *, max_lines: int = 20000) -> List[str]:
    """Load tail lines from activity file."""
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return []
    if max_lines > 0 and len(lines) > int(max_lines):
        lines = lines[-int(max_lines):]
    return lines


def _matches_player(ev: Dict[str, Any], pid: str) -> bool:
    """Check if event matches player."""
    if str(ev.get("player_id") or "") == pid:
        return True
    tg = ev.get("targets")
    if isinstance(tg, list) and any(str(x) == pid for x in tg):
        return True
    return False


def _count_events_in_window(
    workdir: str,
    *,
    player_id: str,
    window_start: int,
    window_end: int,
    event_types: set[str],
    filter_fn: Any = None,
) -> int:
    """Count events matching criteria in tick window [window_start, window_end)."""
    pid = str(player_id or "").strip()
    if not pid:
        return 0

    p = _activity_path(workdir)
    if not p.exists():
        return 0

    lines = _load_tail_lines(p, max_lines=20000)
    if not lines:
        return 0

    count = 0
    for line in lines:
        if not line.strip():
            continue
        ev = None
        try:
            ev = json.loads(line)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            # Skip invalid JSON lines
            _ = e  # Explicitly acknowledge exception
        if ev is None or not isinstance(ev, dict):
            continue

        try:
            t = int(ev.get("tick") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            t = 0

        if t < window_start or t >= window_end:
            continue

        if not _matches_player(ev, pid):
            continue

        ev_type = str(ev.get("type") or "")
        if ev_type not in event_types:
            continue

        if filter_fn is not None:
            if not filter_fn(ev):
                continue

        count += 1

    return count


def _count_key_audit_events_in_window(
    workdir: str,
    *,
    player_id: str,
    window_start: int,
    window_end: int,
    kind: str,
) -> int:
    """Sum qty from ops/keys_audit.jsonl for a player in a tick window.

    Uses the canonical audit log written by keys_audit_v1.append_key_audit_event.
    Falls back to zero if the file is absent (audit is best-effort).
    """
    pid = str(player_id or "").strip()
    if not pid:
        return 0

    audit_path = Path(workdir) / "ops" / "keys_audit.jsonl"
    if not audit_path.exists():
        # Also check the legacy root location
        alt = Path(workdir) / "keys_audit.jsonl"
        if not alt.exists():
            return 0
        audit_path = alt

    lines = _load_tail_lines(audit_path, max_lines=20000)
    total = 0
    for line in lines:
        if not line.strip():
            continue
        ev = None
        try:
            ev = json.loads(line)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            _ = e
        if not isinstance(ev, dict):
            continue
        if str(ev.get("kind") or "") != kind:
            continue
        if str(ev.get("player_id") or "") != pid:
            continue
        t = 0
        try:
            t = int(ev.get("tick") or 0)
        except (ValueError, TypeError) as e:
            _ = e
        if t < window_start or t >= window_end:
            continue
        qty = 0
        try:
            qty = max(0, int(ev.get("qty") or 0))
        except (ValueError, TypeError) as e:
            _ = e
        total += qty
    return total


def _get_stats_value(workdir: str, *, key: str, default: int = 0) -> int:
    """Get value from world.json.stats."""
    wpath = Path(workdir) / "world.json"
    try:
        world_doc = json.loads(wpath.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default
    
    stats = world_doc.get("stats") if isinstance(world_doc.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        return default
    
    try:
        return int(stats.get(key) or default)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def compute_progression_guard(
    workdir: str,
    *,
    player_id: str,
) -> Dict[str, Any]:
    """Compute progression guard status for a player (SSOT, deterministic).

    Args:
        workdir: Game workdir
        player_id: Player ID

    Returns:
        Dict with schema "progression_guard_v1":
        {
            "ok": bool,
            "schema": "progression_guard_v1",
            "tick": int,
            "player_id": str,
            "day_id": int,
            "week_id": int,
            "caps": {
                "daily": {...},
                "weekly": {...}
            },
            "usage": {
                "daily": {...},
                "weekly": {...}
            },
            "status": {
                "daily": {"soft_cap_reached": [], "hard_cap_reached": []},
                "weekly": {...}
            },
            "notes": [...]
        }
    """
    pid = str(player_id or "").strip()
    if not pid:
        return {"ok": False, "error": "missing_player_id"}

    # Load config
    cfg = load_world_config(workdir)
    prog_cfg = cfg.get("progression_guard") if isinstance(cfg.get("progression_guard"), dict) else {}
    if not isinstance(prog_cfg, dict):
        prog_cfg = {}

    enabled = bool(prog_cfg.get("enabled", False))
    if not enabled:
        return {"ok": True, "enabled": False, "schema": "progression_guard_v1"}

    # Get current tick and day/week IDs
    wpath = Path(workdir) / "world.json"
    try:
        world_doc = json.loads(wpath.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"ok": False, "error": "world_load_failed"}

    tick = int(world_doc.get("tick") or 0)
    day_id = day_id_from_tick(workdir, tick=tick)
    week_id = week_id_from_tick(workdir, tick=tick)
    day_len = day_len_ticks(workdir)
    week_len = week_len_ticks(workdir)
    day_start = day_id * day_len
    day_end = (day_id + 1) * day_len
    week_start = week_id * week_len
    week_end = (week_id + 1) * week_len

    # Get caps from config
    daily_caps = prog_cfg.get("daily") if isinstance(prog_cfg.get("daily"), dict) else {}
    weekly_caps = prog_cfg.get("weekly") if isinstance(prog_cfg.get("weekly"), dict) else {}

    # Compute usage
    daily_usage: Dict[str, int] = {}
    weekly_usage: Dict[str, int] = {}

    # Daily: npc_wins
    if "npc_wins" in daily_caps:
        daily_usage["npc_wins"] = _count_events_in_window(
            workdir,
            player_id=pid,
            window_start=day_start,
            window_end=day_end,
            event_types={"npc_reward_applied"},
            filter_fn=lambda ev: (
                str(ev.get("player_id") or "") == pid and
                isinstance(ev.get("payload"), dict) and
                bool(ev.get("payload", {}).get("win"))
            ),
        )

    # Daily: dd_expeditions_completed
    if "dd_expeditions_completed" in daily_caps:
        daily_usage["dd_expeditions_completed"] = _count_events_in_window(
            workdir,
            player_id=pid,
            window_start=day_start,
            window_end=day_end,
            event_types={"expedition_resolved"},
            filter_fn=lambda ev: (
                isinstance(ev.get("payload"), dict) and
                str(ev.get("payload", {}).get("expedition_type") or "") == "dd"
            ),
        )

    # Daily: keys_minted — sum qty from ops/keys_audit.jsonl for this day window.
    if "keys_minted" in daily_caps:
        daily_usage["keys_minted"] = _count_key_audit_events_in_window(
            workdir,
            player_id=pid,
            window_start=day_start,
            window_end=day_end,
            kind="mint",
        )

    # Daily: market_accepts
    if "market_accepts" in daily_caps:
        daily_usage["market_accepts"] = _count_events_in_window(
            workdir,
            player_id=pid,
            window_start=day_start,
            window_end=day_end,
            event_types={"market_offer_taken"},
        )

    # Weekly: wars_participated
    if "wars_participated" in weekly_caps:
        weekly_usage["wars_participated"] = _count_events_in_window(
            workdir,
            player_id=pid,
            window_start=week_start,
            window_end=week_end,
            event_types={"war_declared", "war_accepted", "war_ended"},
        )

    # Weekly: dungeon_runs
    if "dungeon_runs" in weekly_caps:
        weekly_usage["dungeon_runs"] = _count_events_in_window(
            workdir,
            player_id=pid,
            window_start=week_start,
            window_end=week_end,
            event_types={"dungeon_entered", "dungeon_completed"},
        )

    # Weekly: keys_spent — sum qty from ops/keys_audit.jsonl for this week window.
    if "keys_spent" in weekly_caps:
        weekly_usage["keys_spent"] = _count_key_audit_events_in_window(
            workdir,
            player_id=pid,
            window_start=week_start,
            window_end=week_end,
            kind="spend",
        )

    # Compute status (soft/hard caps reached)
    daily_status: Dict[str, List[str]] = {"soft_cap_reached": [], "hard_cap_reached": []}
    weekly_status: Dict[str, List[str]] = {"soft_cap_reached": [], "hard_cap_reached": []}

    for key, usage in sorted(daily_usage.items()):
        cap_def = daily_caps.get(key) if isinstance(daily_caps.get(key), dict) else {}
        soft_cap = int(cap_def.get("soft") or 0)
        hard_cap = int(cap_def.get("hard") or 0)
        
        if hard_cap > 0 and usage >= hard_cap:
            daily_status["hard_cap_reached"].append(key)
        elif soft_cap > 0 and usage >= soft_cap:
            daily_status["soft_cap_reached"].append(key)

    for key, usage in sorted(weekly_usage.items()):
        cap_def = weekly_caps.get(key) if isinstance(weekly_caps.get(key), dict) else {}
        soft_cap = int(cap_def.get("soft") or 0)
        hard_cap = int(cap_def.get("hard") or 0)
        
        if hard_cap > 0 and usage >= hard_cap:
            weekly_status["hard_cap_reached"].append(key)
        elif soft_cap > 0 and usage >= soft_cap:
            weekly_status["soft_cap_reached"].append(key)

    notes: List[str] = []
    if daily_status["hard_cap_reached"]:
        notes.append(f"Daily hard caps reached: {', '.join(daily_status['hard_cap_reached'])}")
    elif daily_status["soft_cap_reached"]:
        notes.append(f"Daily soft caps reached: {', '.join(daily_status['soft_cap_reached'])}")
    
    if weekly_status["hard_cap_reached"]:
        notes.append(f"Weekly hard caps reached: {', '.join(weekly_status['hard_cap_reached'])}")
    elif weekly_status["soft_cap_reached"]:
        notes.append(f"Weekly soft caps reached: {', '.join(weekly_status['soft_cap_reached'])}")

    return {
        "ok": True,
        "schema": "progression_guard_v1",
        "tick": tick,
        "player_id": pid,
        "day_id": day_id,
        "week_id": week_id,
        "caps": {
            "daily": dict(daily_caps),
            "weekly": dict(weekly_caps),
        },
        "usage": {
            "daily": daily_usage,
            "weekly": weekly_usage,
        },
        "status": {
            "daily": daily_status,
            "weekly": weekly_status,
        },
        "notes": notes,
    }


def get_penalty_multiplier(
    workdir: str,
    *,
    player_id: str,
    activity_type: str,  # "dd_expedition" | "daily_reward"
) -> int:
    """Get penalty multiplier (in milli) for an activity based on progression guard.
    
    Returns:
        Multiplier in milli (1000 = no penalty, 500 = 50% penalty, 0 = hard cap)
    """
    pid = str(player_id or "").strip()
    if not pid:
        return 1000

    guard = compute_progression_guard(workdir, player_id=pid)
    if not guard.get("ok") or guard.get("enabled") is False:
        return 1000

    # Check if any hard caps reached
    daily_hard = guard.get("status", {}).get("daily", {}).get("hard_cap_reached", [])
    weekly_hard = guard.get("status", {}).get("weekly", {}).get("hard_cap_reached", [])
    
    if activity_type == "dd_expedition":
        if "dd_expeditions_completed" in daily_hard:
            return 0  # Hard cap: no loot
        if "dd_expeditions_completed" in guard.get("status", {}).get("daily", {}).get("soft_cap_reached", []):
            return 500  # Soft cap: 50% loot
    
    elif activity_type == "daily_reward":
        # Check if any daily hard cap reached
        if daily_hard:
            return 0  # Hard cap: no reward
        # Check if any daily soft cap reached
        daily_soft = guard.get("status", {}).get("daily", {}).get("soft_cap_reached", [])
        if daily_soft:
            return 500  # Soft cap: 50% reward

    return 1000  # No penalty


def write_progression_guard_snapshot(workdir: str) -> None:
    """Write progression guard snapshot to ops/ (best-effort, optional).
    
    Only writes if progression_guard.write_snapshot == True.
    """
    try:
        cfg = load_world_config(workdir)
        prog_cfg = cfg.get("progression_guard") if isinstance(cfg.get("progression_guard"), dict) else {}
        if not isinstance(prog_cfg, dict):
            return
        
        if not bool(prog_cfg.get("write_snapshot", False)):
            return
        
        # Load world to get tick
        wpath = Path(workdir) / "world.json"
        try:
            world_doc = json.loads(wpath.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            return
        
        tick = int(world_doc.get("tick") or 0)
        
        # Collect guard status for all players (best-effort)
        players_path = Path(workdir) / "players.json"
        try:
            players_doc = json.loads(players_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            players_doc = {}
        players_map = players_doc.get("players") if isinstance(players_doc.get("players"), dict) else {}
        
        snapshot: Dict[str, Any] = {
            "schema": "progression_guard_snapshot_v1",
            "tick": tick,
            "day_id": day_id_from_tick(workdir, tick=tick),
            "week_id": week_id_from_tick(workdir, tick=tick),
            "players": {},
        }
        
        # Sample up to 100 players (to avoid huge snapshots)
        player_ids = sorted(players_map.keys())[:100]
        for pid in player_ids:
            guard = None
            try:
                guard = compute_progression_guard(workdir, player_id=pid)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                # Skip failed players
                _ = e  # Explicitly acknowledge exception
            if guard is not None and guard.get("ok") and guard.get("enabled") is not False:
                snapshot["players"][pid] = {
                    "usage": guard.get("usage", {}),
                    "status": guard.get("status", {}),
                }
        
        # Write to ops/
        ops_dir = Path(workdir) / "ops"
        ops_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = ops_dir / "progression_guard_snapshot.json"
        _write_json_atomic(snapshot_path, snapshot)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Best-effort: don't fail if snapshot write fails
        _ = e  # Explicitly acknowledge exception
