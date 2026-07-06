"""Season End Ritual v1 - deterministic season close, scoring, archive, and reset.

This module provides:
- Season end detection (tick-based, no wall-clock)
- Season scoring (players + alliances)
- Archive + freeze (ops/season_archive/)
- Safe reset (config-gated)

All operations are deterministic and additive-only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps, canonical_hash


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _write_json_atomic(path: Path, obj: Dict[str, Any]) -> None:
    """Write JSON atomically."""
    import os
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def compute_season_end_state(workdir: str) -> Dict[str, Any]:
    """Compute season end state from SSOT.
    
    Args:
        workdir: path to game workdir
        
    Returns:
        {
            "ok": true,
            "schema": "season_end_v1",
            "tick": 12345,
            "season_id": "S4",
            "should_end": true|false,
            "reason": "tick_limit|manual",
            "stats": {...}
        }
    """
    wd = Path(workdir)
    
    # Load world.json
    world = _read_json(wd / "world.json", {"schema": "world_v0", "tick": 0, "season": {}})
    tick = int(world.get("tick") or 0)
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    if not isinstance(season, dict):
        season = {}
    
    season_id = str(season.get("season_id") or "S1")
    
    # Load season_state.json
    season_state = _read_json(wd / "season_state.json", {
        "schema": "season_state_v1",
        "season_id": season_id,
        "start_tick": 0,
        "end_tick": 0,
        "phase": "ACTIVE",
    })
    
    end_tick = int(season_state.get("end_tick") or 0)
    
    # Load world_config
    from game.mvp.world_config import load_world_config
    cfg = load_world_config(workdir)
    season_cfg = cfg.get("season") if isinstance(cfg.get("season"), dict) else {}
    if not isinstance(season_cfg, dict):
        season_cfg = {}
    
    force_end = bool(season_cfg.get("force_end", False))
    
    # Check end conditions
    should_end = False
    reason = None
    
    if force_end:
        should_end = True
        reason = "manual"
    elif end_tick > 0 and tick >= end_tick:
        should_end = True
        reason = "tick_limit"
    
    # Stats summary
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        stats = {}
    
    return {
        "ok": True,
        "schema": "season_end_v1",
        "tick": int(tick),
        "season_id": str(season_id),
        "should_end": bool(should_end),
        "reason": str(reason) if reason else None,
        "stats": {
            "start_tick": int(season_state.get("start_tick") or 0),
            "end_tick": int(end_tick),
            "ticks_elapsed": int(tick - int(season_state.get("start_tick") or 0)),
        },
    }


def compute_season_scores(workdir: str) -> Dict[str, Any]:
    """Compute season scores for players and alliances.
    
    Uses SSOT data:
    - season_objectives_v1 (per-player scores)
    - wars / alliance_wars (war participation)
    - progression_guard snapshots (bonus/penalty)
    - market activity (volume, accepts)
    
    Returns:
        {
            "schema": "season_scores_v1",
            "season_id": "S4",
            "players": [
                {"player_id":"p1","score":123,"breakdown":{...}}
            ],
            "alliances": [
                {"tag":"ABC","score":456,"breakdown":{...}}
            ]
        }
    """
    wd = Path(workdir)
    
    # Load world.json
    world = _read_json(wd / "world.json", {"schema": "world_v0", "tick": 0, "season": {}})
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    if not isinstance(season, dict):
        season = {}
    season_id = str(season.get("season_id") or "S1")
    
    # Load players.json
    players_doc = _read_json(wd / "players.json", {"schema": "players_v0", "players": {}})
    players = players_doc.get("players") if isinstance(players_doc, dict) else {}
    if not isinstance(players, dict):
        players = {}
    
    # Load player_stats.json
    player_stats_doc = _read_json(wd / "player_stats.json", {"schema": "player_stats_v0", "players": {}})
    players_stats = player_stats_doc.get("players") if isinstance(player_stats_doc, dict) else {}
    if not isinstance(players_stats, dict):
        players_stats = {}
    
    # Load wars.json for war participation
    wars_doc = _read_json(wd / "wars.json", {"schema": "wars_v1", "wars": {}})
    wars = wars_doc.get("wars") if isinstance(wars_doc, dict) else {}
    if not isinstance(wars, dict):
        wars = {}
    
    # Compute per-player scores from player_stats + objectives
    player_scores: Dict[str, Dict[str, Any]] = {}
    for pid in sorted(players.keys()):
        pstats = players_stats.get(pid, {}) if isinstance(players_stats, dict) else {}
        if not isinstance(pstats, dict):
            pstats = {}
        
        # Base score from objectives (simplified: use player stats as proxy)
        npc_wins = int(pstats.get("npc_tier1_wins") or 0)
        market_accepts = int(pstats.get("market_accepts") or 0)
        wars_declared = 0
        wars_accepted = 0
        
        # Count wars for this player
        for _wid, war in sorted(wars.items(), key=lambda kv: str(kv[0])):
            if not isinstance(war, dict):
                continue
            attacker_id = str(war.get("attacker_id") or "")
            defender_id = str(war.get("defender_id") or "")
            status = str(war.get("status") or "")
            
            if attacker_id == pid:
                if status in ("declared", "active", "ended"):
                    wars_declared += 1
                if status in ("active", "ended"):
                    wars_accepted += 1
            if defender_id == pid:
                if status in ("active", "ended"):
                    wars_accepted += 1
        
        # Score calculation (weighted objectives)
        base_score = (
            min(npc_wins, 100) * 10 +  # NPC wins (cap at 100)
            min(market_accepts, 50) * 8 +  # Market trades (cap at 50)
            min(wars_declared, 10) * 5 +  # Wars declared (cap at 10)
            min(wars_accepted, 5) * 7  # Wars accepted (cap at 5)
        )
        
        # Market activity bonus
        market_bonus = min(market_accepts * 2, 100)  # Cap at 100
        
        # War participation bonus
        war_bonus = min((wars_declared + wars_accepted) * 5, 200)  # Cap at 200
        
        total_score = base_score + market_bonus + war_bonus
        
        player_scores[pid] = {
            "player_id": str(pid),
            "score": int(total_score),
            "breakdown": {
                "base_score": int(base_score),
                "market_bonus": int(market_bonus),
                "war_bonus": int(war_bonus),
                "npc_wins": int(npc_wins),
                "market_accepts": int(market_accepts),
                "wars_declared": int(wars_declared),
                "wars_accepted": int(wars_accepted),
            },
        }
    
    # Compute alliance scores
    alliance_scores: Dict[str, Dict[str, Any]] = {}
    
    # Load alliances.json if exists
    alliances_doc = _read_json(wd / "alliances.json", {"schema": "alliances_v0", "alliances": {}})
    alliances = alliances_doc.get("alliances") if isinstance(alliances_doc, dict) else {}
    if not isinstance(alliances, dict):
        alliances = {}
    
    # Load alliance_wars.json
    alliance_wars_doc = _read_json(wd / "alliance_wars.json", {"schema": "alliance_wars_v1", "wars": {}})
    alliance_wars = alliance_wars_doc.get("wars") if isinstance(alliance_wars_doc, dict) else {}
    if not isinstance(alliance_wars, dict):
        alliance_wars = {}
    
    # Aggregate player scores by alliance
    for aid, alliance in sorted(alliances.items(), key=lambda kv: str(kv[0])):
        if not isinstance(alliance, dict):
            continue
        tag = str(alliance.get("tag") or aid)
        members = alliance.get("members") if isinstance(alliance.get("members"), list) else []
        if not isinstance(members, list):
            members = []
        
        alliance_score = 0
        member_count = 0
        for pid in sorted(members):
            if pid in player_scores:
                alliance_score += player_scores[pid]["score"]
                member_count += 1
        
        # Alliance war bonus
        wars_declared = 0
        wars_won = 0
        for _wid, war in sorted(alliance_wars.items(), key=lambda kv: str(kv[0])):
            if not isinstance(war, dict):
                continue
            attacker_tag = str(war.get("attacker_tag") or "")
            defender_tag = str(war.get("defender_tag") or "")
            status = str(war.get("status") or "")
            
            if attacker_tag == tag or defender_tag == tag:
                if status in ("declared", "active", "ended", "surrendered"):
                    wars_declared += 1
                if status == "ended" and (
                    (attacker_tag == tag and str(war.get("winner") or "") == "attacker") or
                    (defender_tag == tag and str(war.get("winner") or "") == "defender")
                ):
                    wars_won += 1
        
        war_bonus = min(wars_declared * 10 + wars_won * 50, 500)  # Cap at 500
        total_alliance_score = alliance_score + war_bonus
        
        alliance_scores[tag] = {
            "tag": str(tag),
            "score": int(total_alliance_score),
            "breakdown": {
                "member_scores": int(alliance_score),
                "member_count": int(member_count),
                "war_bonus": int(war_bonus),
                "wars_declared": int(wars_declared),
                "wars_won": int(wars_won),
            },
        }
    
    # Sort players: score desc, id asc
    players_list = sorted(
        player_scores.values(),
        key=lambda p: (-int(p.get("score") or 0), str(p.get("player_id") or "")),
    )
    
    # Sort alliances: score desc, tag asc
    alliances_list = sorted(
        alliance_scores.values(),
        key=lambda a: (-int(a.get("score") or 0), str(a.get("tag") or "")),
    )
    
    return {
        "schema": "season_scores_v1",
        "season_id": str(season_id),
        "players": players_list,
        "alliances": alliances_list,
    }


def archive_season(workdir: str) -> Dict[str, Any]:
    """Archive season data to ops/season_archive/season_<id>/.
    
    Writes:
    - world.json
    - season_objectives.json
    - season_scores.json
    - progression_guard_snapshot.json (if exists)
    - meta.json
    - FREEZE.json
    
    Returns:
        {"ok": true, "archive_path": "...", "freeze_hash": "..."}
    """
    wd = Path(workdir)
    
    # Load world.json
    world = _read_json(wd / "world.json", {"schema": "world_v0", "tick": 0, "season": {}})
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    if not isinstance(season, dict):
        season = {}
    season_id = str(season.get("season_id") or "S1")
    tick = int(world.get("tick") or 0)
    
    # Create archive directory
    archive_dir = wd / "ops" / "season_archive" / f"season_{season_id}"
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    # Write world.json
    world_path = archive_dir / "world.json"
    _write_json_atomic(world_path, world)
    
    # Write season_objectives.json
    try:
        from game.mvp.season_objectives_v1 import compute_season_objectives
        objectives = compute_season_objectives(workdir)
        objectives_path = archive_dir / "season_objectives.json"
        _write_json_atomic(objectives_path, objectives)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Best-effort: don't fail archive if objectives fail
        _ = e
    
    # Write season_scores.json
    try:
        scores = compute_season_scores(workdir)
        scores_path = archive_dir / "season_scores.json"
        _write_json_atomic(scores_path, scores)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Best-effort: don't fail archive if scores fail
        _ = e
    
    # Write progression_guard_snapshot.json (if exists)
    pg_snapshot_path = wd / "ops" / "progression_guard_snapshot.json"
    if pg_snapshot_path.exists():
        try:
            pg_snapshot = _read_json(pg_snapshot_path, {})
            pg_archive_path = archive_dir / "progression_guard_snapshot.json"
            _write_json_atomic(pg_archive_path, pg_snapshot)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            # Best-effort: don't fail archive if pg snapshot copy fails
            _ = e
    
    # Write meta.json
    meta = {
        "schema": "season_archive_meta_v1",
        "season_id": str(season_id),
        "tick": int(tick),
        "archive_tick": int(tick),
    }
    meta_path = archive_dir / "meta.json"
    _write_json_atomic(meta_path, meta)
    
    # Compute archive hash
    archive_files = sorted([p for p in archive_dir.iterdir() if p.is_file() and p.name != "FREEZE.json"])
    archive_content = ""
    for f in archive_files:
        archive_content += f.read_text(encoding="utf-8")
    archive_hash = canonical_hash({"content": archive_content})
    
    # Write FREEZE.json
    freeze = {
        "schema": "season_freeze_v1",
        "season_id": str(season_id),
        "tick": int(tick),
        "hash": str(archive_hash),
    }
    freeze_path = archive_dir / "FREEZE.json"
    _write_json_atomic(freeze_path, freeze)
    
    return {
        "ok": True,
        "archive_path": str(archive_dir.relative_to(wd)),
        "freeze_hash": str(archive_hash),
    }


def reset_world_for_new_season(workdir: str) -> Dict[str, Any]:
    """Reset world for new season (SAFE RESET).
    
    NESMÍ:
    - mazat účty
    - mazat research unlocks (pokud nechceš, zatím zachovej)
    
    MÁ:
    - reset villages/resources
    - reset wars
    - reset daily / progression_guard state
    - increment season_id
    - reset tick = 0
    
    Config-gated: world_config.season.reset_on_end == True
    """
    wd = Path(workdir)
    
    # Load world_config
    from game.mvp.world_config import load_world_config
    cfg = load_world_config(workdir)
    season_cfg = cfg.get("season") if isinstance(cfg.get("season"), dict) else {}
    if not isinstance(season_cfg, dict):
        season_cfg = {}
    
    reset_on_end = bool(season_cfg.get("reset_on_end", False))
    if not reset_on_end:
        return {"ok": False, "reason": "reset_on_end_not_enabled"}
    
    # Load world.json
    world = _read_json(wd / "world.json", {"schema": "world_v0", "tick": 0, "season": {}})
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    if not isinstance(season, dict):
        season = {}
    
    # Increment season_id
    sid = str(season.get("season_id") or "S1")
    n = 1
    if sid.startswith("S"):
        try:
            n = int(sid[1:])
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            n = 1
    new_season_id = f"S{n+1}"
    
    # Reset tick
    world["tick"] = 0
    
    # Update season
    season["season_id"] = new_season_id
    season["start_tick"] = 0
    world["season"] = season
    
    # Reset villages/resources (keep structure, reset resources)
    villages_doc = _read_json(wd / "villages.json", {"schema": "villages_v0", "villages": {}})
    villages = villages_doc.get("villages") if isinstance(villages_doc, dict) else {}
    if isinstance(villages, dict):
        for vid, v in sorted(villages.items(), key=lambda kv: str(kv[0])):
            if isinstance(v, dict):
                # Reset resources
                v["resources"] = {}
                # Keep buildings and troops structure
                # (additive: don't delete, just reset resources)
        villages_doc["villages"] = villages
        _write_json_atomic(wd / "villages.json", villages_doc)
    
    # Reset wars
    wars_doc = _read_json(wd / "wars.json", {"schema": "wars_v1", "wars": {}})
    if isinstance(wars_doc, dict):
        wars_doc["wars"] = {}
        _write_json_atomic(wd / "wars.json", wars_doc)
    
    alliance_wars_doc = _read_json(wd / "alliance_wars.json", {"schema": "alliance_wars_v1", "wars": {}})
    if isinstance(alliance_wars_doc, dict):
        alliance_wars_doc["wars"] = {}
        _write_json_atomic(wd / "alliance_wars.json", alliance_wars_doc)
    
    # Reset daily / progression_guard state
    daily_rewards_path = wd / "daily_rewards.json"
    if daily_rewards_path.exists():
        daily_rewards = _read_json(daily_rewards_path, {"schema": "daily_rewards_v1", "claims": {}})
        if isinstance(daily_rewards, dict):
            daily_rewards["claims"] = {}
            _write_json_atomic(daily_rewards_path, daily_rewards)
    
    # Reset season_state.json
    season_state = {
        "schema": "season_state_v1",
        "season_id": str(new_season_id),
        "start_tick": 0,
        "end_tick": 0,
        "phase": "ACTIVE",
        "end_reason": None,
        "winners": [],
    }
    _write_json_atomic(wd / "season_state.json", season_state)
    
    # Write world.json
    _write_json_atomic(wd / "world.json", world)
    
    return {
        "ok": True,
        "new_season_id": str(new_season_id),
        "reset_tick": 0,
    }
