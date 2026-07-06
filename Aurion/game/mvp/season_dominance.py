"""Season Dominance Metrics and End-of-Season Resolution.

- Dominance metrics (kdo vyhrál a proč, top 1%)
- End-of-season resolution (přerozdělení, unlocky, lore impact)
- Stagnation guard (alert pokud se leaderboard nehýbe)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


def write_season_resolution_artifact(
    workdir: str,
    *,
    end_reason: str,
    dominance_metrics: Dict[str, Any],
    resolution: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Write end-of-season resolution artifact.

    Artifact is written to workdir/out/season_resolution.json.
    This file is a stable UI/ops surface for "who won and why".
    """
    wd = Path(workdir)
    out_dir = wd / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    world_path = wd / "world.json"
    tick = 0
    season_id = "S1"
    try:
        if world_path.exists():
            world = json.loads(world_path.read_text(encoding="utf-8"))
            if isinstance(world, dict):
                tick = int(world.get("tick", 0) or 0)
                season = world.get("season") if isinstance(world.get("season"), dict) else {}
                season_id = str(season.get("season_id", season_id))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("SEASON_RESOLUTION_WORLD_LOAD_FAILED") from e

    winners = dominance_metrics.get("winners") if isinstance(dominance_metrics.get("winners"), list) else []
    winner = winners[0] if winners else None

    doc: Dict[str, Any] = {
        "schema": "season_resolution_v1",
        "season_id": str(season_id),
        "tick": int(tick),
        "end_reason": str(end_reason),
        "winner": winner,
        "winners": winners[:10],
        "top_1_percent": dominance_metrics.get("top_1_percent") if isinstance(dominance_metrics.get("top_1_percent"), list) else [],
        "dominance_breakdown": dominance_metrics.get("dominance_breakdown") if isinstance(dominance_metrics.get("dominance_breakdown"), dict) else {},
        "resolution": resolution if isinstance(resolution, dict) else None,
    }

    try:
        (out_dir / "season_resolution.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("SEASON_RESOLUTION_WRITE_FAILED") from e
    return doc


def compute_dominance_metrics(workdir: str) -> Dict[str, Any]:
    """Vypočítat dominance metrics: kdo vyhrál a proč, top 1%.
    
    Returns:
        {
            "winners": [{"player_id": str, "score": int, "rank": int, "reason": str}],
            "top_1_percent": [{"player_id": str, "score": int, "rank": int}],
            "dominance_breakdown": {
                "by_power": [...],
                "by_resources": [...],
                "by_troops": [...],
                "by_market_volume": [...],
            }
        }
    """
    wd = Path(workdir)
    
    # Load state
    world_path = wd / "world.json"
    villages_path = wd / "villages.json"
    players_path = wd / "players.json"
    
    if not world_path.exists() or not villages_path.exists():
        return {"winners": [], "top_1_percent": [], "dominance_breakdown": {}}
    
    try:
        world = json.loads(world_path.read_text(encoding="utf-8"))
        villages_doc = json.loads(villages_path.read_text(encoding="utf-8"))
        players_doc = json.loads(players_path.read_text(encoding="utf-8")) if players_path.exists() else {"players": {}}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return {"winners": [], "top_1_percent": [], "dominance_breakdown": {}}
    
    villages = villages_doc.get("villages") if isinstance(villages_doc, dict) else {}
    players = players_doc.get("players") if isinstance(players_doc, dict) else {}
    
    # Compute scores by different metrics
    power_scores: Dict[str, int] = {}
    resource_scores: Dict[str, int] = {}
    troop_scores: Dict[str, int] = {}
    market_volume_scores: Dict[str, int] = {}
    dominance_points_scores: Dict[str, int] = {}
    
    # Power score: resources + troops
    if isinstance(villages, dict):
        for village in villages.values():
            if not isinstance(village, dict):
                continue
            owner = str(village.get("owner_id", ""))
            if not owner:
                continue
            
            resources = village.get("resources") if isinstance(village.get("resources"), dict) else {}
            troops = village.get("troops") if isinstance(village.get("troops"), dict) else {}
            
            res_sum = sum(int(resources.get(k, 0) or 0) for k in ("wood", "clay", "iron", "food"))
            troop_sum = sum(int(troops.get(k, 0) or 0) for k in ("militia", "archer"))
            
            power_scores[owner] = int(power_scores.get(owner, 0)) + int(res_sum) + (10 * int(troop_sum))
            resource_scores[owner] = int(resource_scores.get(owner, 0)) + int(res_sum)
            troop_scores[owner] = int(troop_scores.get(owner, 0)) + int(troop_sum)
    
    # Market volume from season metrics
    try:
        from game.mvp.season_v1 import _market_metrics_from_journals
        market_metrics = _market_metrics_from_journals(str(workdir))
        trader_volume = market_metrics.get("trader_volume") if isinstance(market_metrics.get("trader_volume"), dict) else {}
        if isinstance(trader_volume, dict):
            for pid, volume in trader_volume.items():
                market_volume_scores[str(pid)] = int(volume)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, ImportError) as e:
        raise AssertionError("SEASON_DOMINANCE_MARKET_VOLUME_FAILED") from e

    # Optional: dominance points (SSOT world.stats) if present.
    try:
        stats0 = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        dp0 = stats0.get("dominance_points_by_player") if isinstance(stats0.get("dominance_points_by_player"), dict) else {}
        if isinstance(dp0, dict):
            for pid, pts in dp0.items():
                dominance_points_scores[str(pid)] = int(pts or 0)
    except (ValueError, TypeError):
        dominance_points_scores = {}
    
    # Determine winners.
    # If dominance points exist (>0), they become the primary season dominance axis.
    use_dominance_points = any(int(v or 0) > 0 for v in dominance_points_scores.values())
    sorted_power = sorted(power_scores.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))
    sorted_dp = sorted(dominance_points_scores.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))

    primary = sorted_dp if use_dominance_points else sorted_power
    
    winners: List[Dict[str, Any]] = []
    for rank, (pid, score) in enumerate(primary[:10], start=1):
        # Determine reason for dominance
        reasons = []
        if resource_scores.get(pid, 0) > 0:
            reasons.append("resources")
        if troop_scores.get(pid, 0) > 0:
            reasons.append("military")
        if market_volume_scores.get(pid, 0) > 0:
            reasons.append("trade")
        
        reason = "balanced" if len(reasons) >= 2 else (reasons[0] if reasons else "power")
        
        winners.append({
            "player_id": str(pid),
            "score": int(score),
            "rank": int(rank),
            "reason": str(reason),
            "breakdown": {
                "resources": int(resource_scores.get(pid, 0)),
                "troops": int(troop_scores.get(pid, 0)),
                "market_volume": int(market_volume_scores.get(pid, 0)),
                "dominance_points": int(dominance_points_scores.get(pid, 0)),
            }
        })
    
    # Top 1% (if we have enough players)
    total_players = len(set(list(power_scores.keys()) + list(dominance_points_scores.keys())))
    top_1_percent_count = max(1, total_players // 100)
    top_1_percent = [
        {"player_id": str(pid), "score": int(score), "rank": int(rank)}
        for rank, (pid, score) in enumerate(primary[:top_1_percent_count], start=1)
    ]
    
    # Dominance breakdown
    dominance_breakdown = {
        "by_power": [
            {"player_id": str(pid), "score": int(score), "rank": int(rank)}
            for rank, (pid, score) in enumerate(sorted_power[:10], start=1)
        ],
        "by_dominance_points": [
            {"player_id": str(pid), "score": int(score), "rank": int(rank)}
            for rank, (pid, score) in enumerate(sorted_dp[:10], start=1)
        ],
        "by_resources": [
            {"player_id": str(pid), "score": int(score), "rank": int(rank)}
            for rank, (pid, score) in enumerate(
                sorted(resource_scores.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))[:10],
                start=1
            )
        ],
        "by_troops": [
            {"player_id": str(pid), "score": int(score), "rank": int(rank)}
            for rank, (pid, score) in enumerate(
                sorted(troop_scores.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))[:10],
                start=1
            )
        ],
        "by_market_volume": [
            {"player_id": str(pid), "score": int(score), "rank": int(rank)}
            for rank, (pid, score) in enumerate(
                sorted(market_volume_scores.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))[:10],
                start=1
            )
        ],
    }
    
    # Write dominance metrics to SSOT (season_state.json) - fail-closed
    season_state_path = wd / "season_state.json"
    season_state = {}
    if season_state_path.exists():
        season_state = json.loads(season_state_path.read_text(encoding="utf-8"))
        if not isinstance(season_state, dict):
            season_state = {}
    
    # Update dominance metrics in season state (SSOT)
    season_state["dominance_metrics"] = {
        "winners": winners,
        "top_1_percent": top_1_percent,
        "dominance_breakdown": dominance_breakdown,
        "computed_tick": int(world.get("tick", 0) or 0),
    }
    
    # Check win condition: player with score > threshold wins.
    # If dominance points are present, use a separate threshold (dominance_win_threshold) if configured.
    win_threshold_default = 100000
    if use_dominance_points:
        try:
            params0 = world.get("params") if isinstance(world.get("params"), dict) else {}
            win_threshold_default = int(params0.get("dominance_win_threshold") or 1000)
        except (ValueError, TypeError):
            win_threshold_default = 1000
    win_threshold = int(season_state.get("win_threshold", win_threshold_default) or win_threshold_default)
    winner = None
    if winners and winners[0].get("score", 0) >= win_threshold:
        winner = winners[0]
        season_state["win_condition_met"] = True
        season_state["winner"] = winner
    else:
        season_state["win_condition_met"] = False
        season_state["winner"] = None
    
    # Fail-closed: must write season_state.json
    try:
        season_state_path.write_text(canonical_dumps(season_state) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("SEASON_STATE_WRITE_FAILED") from e
    
    return {
        "winners": winners,
        "top_1_percent": top_1_percent,
        "dominance_breakdown": dominance_breakdown,
        "win_condition_met": season_state.get("win_condition_met", False) if "season_state" in locals() else False,
        "winner": season_state.get("winner") if "season_state" in locals() else None,
    }


def check_stagnation(workdir: str, window_ticks: int = 1000) -> Dict[str, Any]:
    """Stagnation guard: alert pokud se leaderboard nehýbe.
    
    Kontroluje, zda se top 10 leaderboard změnil v posledních N ticích.
    
    Returns:
        {"ok": bool, "stagnant": bool, "last_change_tick": int, "warning": Optional[str]}
    """
    wd = Path(workdir)
    
    # Load current leaderboard
    current_metrics = compute_dominance_metrics(str(workdir))
    current_top10 = [w.get("player_id") for w in current_metrics.get("winners", [])[:10]]
    
    # Check historical snapshots
    ops = wd / "ops"
    snapshots_path = ops / "leaderboard_snapshots.jsonl"
    
    if not snapshots_path.exists():
        # First snapshot - not stagnant
        _write_leaderboard_snapshot(workdir, current_top10)
        return {"ok": True, "stagnant": False, "last_change_tick": 0, "warning": None}
    
    # Find last change
    last_change_tick = 0
    try:
        lines = snapshots_path.read_text(encoding="utf-8").splitlines()
        for line in reversed(lines[-100:]):  # Check last 100 snapshots
            if not line.strip():
                continue
            try:
                snap = json.loads(line)
                snap_top10 = snap.get("top10") if isinstance(snap.get("top10"), list) else []
                snap_tick = int(snap.get("tick", 0) or 0)
                
                # Compare (order matters for stagnation)
                if snap_top10 != current_top10:
                    last_change_tick = int(snap_tick)
                    break
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                raise AssertionError("SEASON_DOMINANCE_COMPUTE_CONTINUE_FORBIDDEN") from e
    except (OSError, ValueError, TypeError, UnicodeDecodeError) as e:
        raise AssertionError("SEASON_DOMINANCE_EVENT_PARSE_FAILED") from e
    
    # Check if stagnant
    world_path = wd / "world.json"
    current_tick = 0
    try:
        if world_path.exists():
            world = json.loads(world_path.read_text(encoding="utf-8"))
            current_tick = int(world.get("tick", 0) or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("SEASON_DOMINANCE_TICK_LOAD_FAILED") from e
    
    ticks_since_change = int(current_tick) - int(last_change_tick)
    stagnant = ticks_since_change >= int(window_ticks)
    
    warning = None
    if stagnant:
        warning = f"Leaderboard stagnation: no change in top 10 for {ticks_since_change} ticks"
        _write_stagnation_alert(workdir, ticks_since_change=ticks_since_change, current_top10=current_top10)
    
    # Write current snapshot
    _write_leaderboard_snapshot(workdir, current_top10)
    
    return {
        "ok": True,
        "stagnant": bool(stagnant),
        "last_change_tick": int(last_change_tick),
        "ticks_since_change": int(ticks_since_change),
        "warning": warning,
    }


def _write_leaderboard_snapshot(workdir: str, top10: List[str]) -> None:
    """Zapsat leaderboard snapshot."""
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "leaderboard_snapshots.jsonl"
    
    world_path = wd / "world.json"
    tick = 0
    try:
        if world_path.exists():
            world = json.loads(world_path.read_text(encoding="utf-8"))
            tick = int(world.get("tick", 0) or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("SEASON_DOMINANCE_TICK_LOAD_FAILED") from e
    
    snap = {
        "schema": "leaderboard_snapshot_v1",
        "tick": int(tick),
        "top10": [str(pid) for pid in top10[:10]],
    }
    
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(snap) + "\n")
    
    # Bounded tail
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) > 1000:
        tail = "\n".join(lines[-1000:]) + "\n"
        p.write_text(tail, encoding="utf-8")


def _write_stagnation_alert(workdir: str, *, ticks_since_change: int, current_top10: List[str]) -> None:
    """Zapsat stagnation alert."""
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "stagnation_alerts.jsonl"
    
    world_path = wd / "world.json"
    tick = 0
    try:
        if world_path.exists():
            world = json.loads(world_path.read_text(encoding="utf-8"))
            tick = int(world.get("tick", 0) or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("SEASON_DOMINANCE_TICK_LOAD_FAILED") from e
    
    alert = {
        "schema": "stagnation_alert_v1",
        "tick": int(tick),
        "ticks_since_change": int(ticks_since_change),
        "current_top10": [str(pid) for pid in current_top10[:10]],
    }
    
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(alert) + "\n")
    
    # Bounded tail
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) > 1000:
        tail = "\n".join(lines[-1000:]) + "\n"
        p.write_text(tail, encoding="utf-8")


def apply_end_of_season_resolution(
    workdir: str,
    winners: List[Dict[str, Any]],
    *,
    unlock_rewards: bool = True,
    lore_impact: bool = True,
) -> Dict[str, Any]:
    """End-of-season resolution: přerozdělení, unlocky, lore impact.
    
    Returns:
        {
            "applied": bool,
            "rewards_distributed": int,
            "unlocks_granted": [str],
            "lore_entries": [str]
        }
    """
    wd = Path(workdir)
    
    # Load season state
    season_state_path = wd / "season_state.json"
    season_state = {}
    if season_state_path.exists():
        try:
            season_state = json.loads(season_state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            # Record error instead of swallowing
            _write_ops_error(workdir, "season_state_load_failed", str(e), type(e).__name__)
            raise AssertionError(f"SEASON_STATE_LOAD_FAILED: {str(e)}") from e
    
    season_id = str(season_state.get("season_id", "S1"))
    
    # Apply rewards (via season_v1.apply_season_rewards)
    rewards_distributed = 0
    if unlock_rewards:
        try:
            from game.mvp.season_v1 import apply_season_rewards
            rewards_result = apply_season_rewards(str(workdir))
            if isinstance(rewards_result, dict):
                rewards_distributed = int(rewards_result.get("applied", 0) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, ImportError) as e:
            # Record error instead of swallowing
            _write_ops_error(workdir, "season_rewards_apply_failed", str(e), type(e).__name__)
            # Don't raise - rewards are optional, but log the failure
    
    # Grant unlocks (research unlocks, cosmetic unlocks, etc.)
    unlocks_granted: List[str] = []
    unlock_errors: List[Dict[str, Any]] = []
    
    for winner in winners[:3]:  # Top 3 get special unlocks
        pid = str(winner.get("player_id", ""))
        rank = int(winner.get("rank", 0) or 0)
        if not pid:
            continue
        
        unlock_id = f"season_{season_id}_winner_{rank}"
        
        try:
            # Grant unlock as item (non-transferable token)
            from game.mvp.items import add_items
            from game.mvp.minting import mint_items
            
            # Get research identity to apply modifiers
            from game.mvp.research_identity import get_research_identity
            identity = get_research_identity(str(workdir), pid)
            identity_impact = identity.get("identity_impact", {})
            
            # Grant unlock token
            unlock_token_id = f"token/season_unlock_{unlock_id}"
            mint_result = mint_items(
                str(workdir),
                player_id=pid,
                items={unlock_token_id: 1},
                source="season_reward",
                source_ref=f"season_{season_id}_rank_{rank}",
                tick=_get_current_tick(workdir),
            )
            
            if mint_result.get("ok"):
                unlocks_granted.append(unlock_id)
                
                # Apply research modifier unlock (if applicable)
                # Top 3 winners get research branch unlock based on their identity
                if rank <= 3:
                    # Grant research book based on winner's identity path
                    branches = identity.get("branches", {})
                    path_choice = branches.get("path", "A")
                    research_book_id = f"book/season_winner_{path_choice}_rank_{rank}"
                    
                    # Research unlock: fail-closed (record error if fails)
                    research_mint = mint_items(
                        str(workdir),
                        player_id=pid,
                        items={research_book_id: 1},
                        source="season_reward",
                        source_ref=f"season_{season_id}_research_unlock_rank_{rank}",
                        tick=_get_current_tick(workdir),
                    )
                    if research_mint.get("ok"):
                        unlocks_granted.append(f"research_{research_book_id}")
                    else:
                        unlock_errors.append({
                            "player_id": pid,
                            "unlock_id": f"research_{research_book_id}",
                            "error": research_mint.get("error", "unknown"),
                        })
            else:
                unlock_errors.append({
                    "player_id": pid,
                    "unlock_id": unlock_id,
                    "error": mint_result.get("error", "unknown"),
                })
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            # Record error instead of swallowing
            unlock_errors.append({
                "player_id": pid,
                "unlock_id": unlock_id,
                "error": str(e),
                "type": type(e).__name__,
            })
            _write_ops_error(workdir, "unlock_grant_failed", f"{pid}:{unlock_id}:{str(e)}", type(e).__name__)
    
    # Lore impact (write to ops/lore.jsonl)
    lore_entries: List[str] = []
    if lore_impact and winners:
        top_winner = winners[0]
        pid = str(top_winner.get("player_id", ""))
        reason = str(top_winner.get("reason", "power"))
        
        lore_entry = f"Season {season_id} was won by {pid} through {reason} dominance."
        lore_entries.append(lore_entry)
        
        _write_lore_entry(workdir, season_id=season_id, entry=lore_entry)
    
    return {
        "applied": True,
        "rewards_distributed": int(rewards_distributed),
        "unlocks_granted": unlocks_granted,
        "unlock_errors": unlock_errors,
        "lore_entries": lore_entries,
    }


def _get_current_tick(workdir: str) -> int:
    """Get current tick from world.json."""
    wd = Path(workdir)
    world_path = wd / "world.json"
    if world_path.exists():
        try:
            world = json.loads(world_path.read_text(encoding="utf-8"))
            return int(world.get("tick", 0) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise AssertionError("SEASON_DOMINANCE_EXPORT_WRITE_FAILED") from e
    return 0


def _write_ops_error(workdir: str, error_code: str, detail: str, error_type: str) -> None:
    """Write error to ops/errors.jsonl (deterministic error reporting)."""
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "errors.jsonl"
    
    tick = _get_current_tick(workdir)
    
    error_entry = {
        "schema": "ops_error_v1",
        "tick": int(tick),
        "error_code": str(error_code),
        "detail": str(detail),
        "error_type": str(error_type),
    }
    
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(error_entry) + "\n")
    
    # Bounded tail
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) > 1000:
        tail = "\n".join(lines[-1000:]) + "\n"
        p.write_text(tail, encoding="utf-8")


def _write_lore_entry(workdir: str, *, season_id: str, entry: str) -> None:
    """Zapsat lore entry."""
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "lore.jsonl"
    
    world_path = wd / "world.json"
    tick = 0
    try:
        if world_path.exists():
            world = json.loads(world_path.read_text(encoding="utf-8"))
            tick = int(world.get("tick", 0) or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("SEASON_DOMINANCE_TICK_LOAD_FAILED") from e
    
    lore = {
        "schema": "lore_entry_v1",
        "tick": int(tick),
        "season_id": str(season_id),
        "entry": str(entry),
    }
    
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(lore) + "\n")
    
    # Bounded tail
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) > 1000:
        tail = "\n".join(lines[-1000:]) + "\n"
        p.write_text(tail, encoding="utf-8")
