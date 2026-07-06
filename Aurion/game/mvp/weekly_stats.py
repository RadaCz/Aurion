"""KROK 78: Weekly stats tracking (backend truth).

Tracks weekly metrics per player:
- raid_wins: NPC attack wins
- dungeon_clears: Dungeon completions
- trades: Market trades completed
- votes: DAO votes cast
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps

from game.mvp.metrics import week_id_from_tick


def _read_json(p: Path, default: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Read JSON file.

    Backward/forward compatible helper:
    - some call sites pass (p, default)
    - some call sites pass only (p)
    """
    if default is None:
        default = {}
    if not p.exists():
        return dict(default)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return dict(default)


def _write_json(p: Path, data: Any) -> None:
    """Write JSON file using canonical_dumps."""
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(data) + "\n", encoding="utf-8")


def _get_week_id(workdir: str, tick: int) -> int:
    """Get deterministic week_id from tick using world_config.metrics.week_len."""
    return week_id_from_tick(workdir, tick=int(tick))


def _get_or_init_weekly_stats(workdir: str) -> Dict[str, Any]:
    """Get or initialize weekly_stats.json."""
    wd = Path(workdir)
    stats_file = wd / "weekly_stats.json"
    
    if stats_file.exists():
        doc = _read_json(stats_file)
    else:
        doc = {"schema": "weekly_stats_v1", "weeks": {}}
    
    if "weeks" not in doc:
        doc["weeks"] = {}
    
    return doc


def _get_player_weekly(workdir: str, player_id: str, tick: int) -> Dict[str, int]:
    """Get or create weekly stats for a player in current week."""
    doc = _get_or_init_weekly_stats(workdir)
    week_id = _get_week_id(workdir, tick)
    
    if str(week_id) not in doc["weeks"]:
        doc["weeks"][str(week_id)] = {}
    
    week_data = doc["weeks"][str(week_id)]
    if player_id not in week_data:
        week_data[player_id] = {
            "raid_wins": 0,
            "dungeon_clears": 0,
            "trades": 0,
            "votes": 0
        }
    
    return week_data[player_id]


def _save_weekly_stats(workdir: str, doc: Dict[str, Any]) -> None:
    """Save weekly_stats.json."""
    wd = Path(workdir)
    stats_file = wd / "weekly_stats.json"
    _write_json(stats_file, doc)


def increment_raid_win(workdir: str, player_id: str, tick: int) -> None:
    """Increment raid win count for player in current week."""
    doc = _get_or_init_weekly_stats(workdir)
    week_id = _get_week_id(workdir, tick)
    
    if str(week_id) not in doc["weeks"]:
        doc["weeks"][str(week_id)] = {}
    
    week_data = doc["weeks"][str(week_id)]
    if player_id not in week_data:
        week_data[player_id] = {"raid_wins": 0, "dungeon_clears": 0, "trades": 0, "votes": 0}
    
    week_data[player_id]["raid_wins"] = int(week_data[player_id].get("raid_wins", 0)) + 1
    _save_weekly_stats(workdir, doc)


def increment_dungeon_clear(workdir: str, player_id: str, tick: int) -> None:
    """Increment dungeon clear count for player in current week."""
    doc = _get_or_init_weekly_stats(workdir)
    week_id = _get_week_id(workdir, tick)
    
    if str(week_id) not in doc["weeks"]:
        doc["weeks"][str(week_id)] = {}
    
    week_data = doc["weeks"][str(week_id)]
    if player_id not in week_data:
        week_data[player_id] = {"raid_wins": 0, "dungeon_clears": 0, "trades": 0, "votes": 0}
    
    week_data[player_id]["dungeon_clears"] = int(week_data[player_id].get("dungeon_clears", 0)) + 1
    _save_weekly_stats(workdir, doc)


def increment_trade(workdir: str, player_id: str, tick: int) -> None:
    """Increment trade count for player in current week."""
    doc = _get_or_init_weekly_stats(workdir)
    week_id = _get_week_id(workdir, tick)
    
    if str(week_id) not in doc["weeks"]:
        doc["weeks"][str(week_id)] = {}
    
    week_data = doc["weeks"][str(week_id)]
    if player_id not in week_data:
        week_data[player_id] = {"raid_wins": 0, "dungeon_clears": 0, "trades": 0, "votes": 0}
    
    week_data[player_id]["trades"] = int(week_data[player_id].get("trades", 0)) + 1
    _save_weekly_stats(workdir, doc)


def increment_vote(workdir: str, player_id: str, tick: int) -> None:
    """Increment vote count for player in current week."""
    doc = _get_or_init_weekly_stats(workdir)
    week_id = _get_week_id(workdir, tick)
    
    if str(week_id) not in doc["weeks"]:
        doc["weeks"][str(week_id)] = {}
    
    week_data = doc["weeks"][str(week_id)]
    if player_id not in week_data:
        week_data[player_id] = {"raid_wins": 0, "dungeon_clears": 0, "trades": 0, "votes": 0}
    
    week_data[player_id]["votes"] = int(week_data[player_id].get("votes", 0)) + 1
    _save_weekly_stats(workdir, doc)


def get_weekly_stats(workdir: str, player_id: str, tick: int) -> Dict[str, int]:
    """Get weekly stats for player in current week."""
    return _get_player_weekly(workdir, player_id, tick)


# KROK 133: Weekly badge thresholds (single source of truth)
WEEKLY_BADGE_THRESHOLDS = {
    "raid_wins": 5,
    "dungeon_clears": 3,
    "trades": 10,
    "votes": 5
}


def get_weekly_badges(workdir: str, player_id: str, tick: int) -> List[str]:
    """KROK 91: Get weekly badges for player based on stats."""
    stats = get_weekly_stats(workdir, player_id, tick)
    badges = []
    
    # KROK 133: Use WEEKLY_BADGE_THRESHOLDS (single source of truth)
    if stats.get("raid_wins", 0) >= WEEKLY_BADGE_THRESHOLDS["raid_wins"]:
        badges.append("Raider")
    if stats.get("dungeon_clears", 0) >= WEEKLY_BADGE_THRESHOLDS["dungeon_clears"]:
        badges.append("Delver")
    if stats.get("trades", 0) >= WEEKLY_BADGE_THRESHOLDS["trades"]:
        badges.append("Trader")
    if stats.get("votes", 0) >= WEEKLY_BADGE_THRESHOLDS["votes"]:
        badges.append("Citizen")
    
    return badges
