"""Daily Quests v2: SSOT evaluation based on activity_events.jsonl.

Deterministic daily quest computation without scanning full history.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from game.mvp.activity import _activity_path
from game.mvp.metrics import day_id_from_tick, day_len_ticks
from game.mvp.world_config import load_world_config


def _matches_player(ev: Dict[str, Any], pid: str) -> bool:
    """Check if event matches player (direct or via targets)."""
    if str(ev.get("player_id") or "") == pid:
        return True
    tg = ev.get("targets")
    if isinstance(tg, list) and any(str(x) == pid for x in tg):
        return True
    return False


def _load_tail_lines(p: Path, *, max_lines: int = 20000) -> List[str]:
    """Load tail lines from activity file (same pattern as daily_quests.py)."""
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return []
    if max_lines > 0 and len(lines) > int(max_lines):
        lines = lines[-int(max_lines):]
    return lines


def _count_events_in_window(
    workdir: str,
    *,
    player_id: str,
    day_start: int,
    day_end: int,
    event_types: set[str],
    filter_fn: Any = None,
) -> int:
    """Count events matching criteria in tick window [day_start, day_end)."""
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

        if t < day_start or t >= day_end:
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


def compute_daily_quests(workdir: str, *, player_id: str) -> Dict[str, Any]:
    """Compute daily quests for a player (SSOT, deterministic).

    Args:
        workdir: Game workdir
        player_id: Player ID

    Returns:
        Dict with schema "daily_quests_v2":
        {
            "ok": bool,
            "schema": "daily_quests_v2",
            "tick": int,
            "day_id": int,
            "player_id": str,
            "items": [
                {
                    "id": str,
                    "title": str,
                    "done": bool,
                    "have": int,
                    "need": int,
                    "reward_preview": dict,
                }
            ],
            "summary": {
                "total": int,
                "done": int,
            }
        }
    """
    pid = str(player_id or "").strip()
    if not pid:
        return {"ok": False, "error": "missing_player_id"}

    # Load config
    cfg = load_world_config(workdir)
    daily_cfg = cfg.get("daily") if isinstance(cfg.get("daily"), dict) else {}
    if not isinstance(daily_cfg, dict):
        daily_cfg = {}

    v2_enabled = bool(daily_cfg.get("v2_enabled", False))
    if not v2_enabled:
        return {"ok": True, "enabled": False, "schema": "daily_quests_v2"}

    # Get current tick and day_id
    wpath = Path(workdir) / "world.json"
    try:
        world_doc = json.loads(wpath.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"ok": False, "error": "world_load_failed"}

    tick = int(world_doc.get("tick") or 0)
    day_id = day_id_from_tick(workdir, tick=tick)
    day_len = day_len_ticks(workdir)
    day_start = day_id * day_len
    day_end = (day_id + 1) * day_len

    # Get quest kinds from config (with defaults)
    kinds = daily_cfg.get("kinds")
    if not isinstance(kinds, list):
        kinds = ["npc_tier1_win", "create_offer", "accept_offer"]

    # Expand with new kinds if not present
    default_kinds = ["npc_tier1_win", "create_offer", "accept_offer", "expedition_dd_complete", "research_start_or_complete"]
    for dk in default_kinds:
        if dk not in kinds:
            kinds.append(dk)

    # Quest definitions
    quest_defs: Dict[str, Dict[str, Any]] = {
        "npc_tier1_win": {
            "title": "Win vs NPC Tier 1",
            "need": 1,
            "event_types": {"npc_reward_applied"},
            "filter_fn": lambda ev: (
                str(ev.get("player_id") or "") == pid and
                isinstance(ev.get("payload"), dict) and
                int(ev.get("payload", {}).get("tier") or 0) == 1 and
                bool(ev.get("payload", {}).get("win"))
            ),
        },
        "create_offer": {
            "title": "Create Market Offer",
            "need": 1,
            "event_types": {"market_offer_created"},
            "filter_fn": None,
        },
        "accept_offer": {
            "title": "Accept Market Offer",
            "need": 1,
            "event_types": {"market_offer_taken"},
            "filter_fn": None,
        },
        "expedition_dd_complete": {
            "title": "Complete DD Expedition",
            "need": 1,
            "event_types": {"expedition_resolved"},
            "filter_fn": lambda ev: (
                isinstance(ev.get("payload"), dict) and
                str(ev.get("payload", {}).get("expedition_type") or "") == "dd"
            ),
        },
        "research_start_or_complete": {
            "title": "Start or Complete Research",
            "need": 1,
            "event_types": {"research_started", "research_completed"},
            "filter_fn": None,
        },
    }

    # Get reward from config
    reward = daily_cfg.get("reward")
    if not isinstance(reward, dict):
        reward = {"wood": 40, "clay": 40}

    # Compute each quest
    items: List[Dict[str, Any]] = []
    for kind in sorted(kinds):
        if kind not in quest_defs:
            continue
        defn = quest_defs[kind]
        have = _count_events_in_window(
            workdir,
            player_id=pid,
            day_start=day_start,
            day_end=day_end,
            event_types=defn["event_types"],
            filter_fn=defn.get("filter_fn"),
        )
        need = int(defn.get("need") or 1)
        done = have >= need

        items.append({
            "id": f"d_{kind}",
            "title": str(defn.get("title") or kind),
            "done": done,
            "have": have,
            "need": need,
            "reward_preview": dict(reward),
        })

    # Summary
    total = len(items)
    done_count = sum(1 for item in items if item["done"])

    return {
        "ok": True,
        "schema": "daily_quests_v2",
        "tick": tick,
        "day_id": day_id,
        "player_id": pid,
        "items": items,
        "summary": {
            "total": total,
            "done": done_count,
        },
    }
