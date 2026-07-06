"""Weekly Rewards v1: Idempotent weekly chest claim system.

Goal: add a longer-arc reward loop that complements Daily Loop v2.

Design constraints:
- Deterministic: derived from truth (world tick + weekly_stats.json + config).
- Idempotent: at most one claim per player per week.
- Truth mutation is executed via command queue (CLAIM_WEEKLY_REWARD) to keep tick-loop ownership.

Files:
- workdir/weekly_rewards.json : claim ledger (SSOT for idempotence)
- workdir/weekly_stats.json   : activity counters (raids/dungeons/trades/votes)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

from aurion_core.canonical_json import canonical_dumps

from game.mvp.metrics import week_id_from_tick
from game.mvp.world_config import load_world_config


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    try:
        tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)


def load_weekly_rewards_state(workdir: str) -> Dict[str, Any]:
    wd = Path(workdir)
    return _read_json(wd / "weekly_rewards.json", {"schema": "weekly_rewards_v1", "claims": {}})


def save_weekly_rewards_state(workdir: str, state: Dict[str, Any]) -> None:
    wd = Path(workdir)
    _write_json_atomic(wd / "weekly_rewards.json", state)


def _load_weekly_stats(workdir: str) -> Dict[str, Any]:
    wd = Path(workdir)
    return _read_json(wd / "weekly_stats.json", {"schema": "weekly_stats_v1", "weeks": {}})


def _weights_from_cfg(cfg: Dict[str, Any]) -> Dict[str, int]:
    # Small, transparent weighting (deterministic & config-driven).
    w = cfg.get("points_weights") if isinstance(cfg.get("points_weights"), dict) else {}
    def _get(k: str, d: int) -> int:
        try:
            v = int(w.get(k) or d)
        except (ValueError, TypeError):
            v = d
        if v <= 0:
            v = d
        return int(v)
    return {
        "raid_wins": _get("raid_wins", 1),
        "dungeon_clears": _get("dungeon_clears", 3),
        "trades": _get("trades", 1),
        "votes": _get("votes", 2),
    }


def _compute_points(stats_row: Dict[str, Any], weights: Dict[str, int]) -> Tuple[int, Dict[str, int]]:
    parts: Dict[str, int] = {}
    total = 0
    for k in ("raid_wins", "dungeon_clears", "trades", "votes"):
        try:
            v = int(stats_row.get(k) or 0)
        except (ValueError, TypeError):
            v = 0
        if v < 0:
            v = 0
        pts = int(v) * int(weights.get(k) or 0)
        parts[k] = int(pts)
        total += int(pts)
    return int(total), parts


def compute_weekly_quest_status(workdir: str, *, player_id: str) -> Dict[str, Any]:
    pid = str(player_id or "").strip()
    if not pid:
        return {"enabled": False}

    cfg = load_world_config(workdir)
    weekly_cfg = cfg.get("weekly_rewards") if isinstance(cfg.get("weekly_rewards"), dict) else {}
    if not isinstance(weekly_cfg, dict):
        weekly_cfg = {}

    enabled = bool(weekly_cfg.get("v1_enabled", False))
    if not enabled:
        return {"enabled": False}

    # Determine current week from world tick.
    wd = Path(workdir)
    try:
        world_doc = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"enabled": True, "error": "world_load_failed"}

    tick = int(world_doc.get("tick") or 0)
    week_id = week_id_from_tick(workdir, tick=tick)

    stats = _load_weekly_stats(workdir)
    weeks = stats.get("weeks") if isinstance(stats.get("weeks"), dict) else {}
    row = weeks.get(str(week_id), {}).get(pid, {}) if isinstance(weeks.get(str(week_id), {}), dict) else {}
    if not isinstance(row, dict):
        row = {}

    weights = _weights_from_cfg(weekly_cfg)
    points, parts = _compute_points(row, weights)

    try:
        target = int(weekly_cfg.get("points_target") or 10)
    except (ValueError, TypeError):
        target = 10
    if target <= 0:
        target = 10

    reward = weekly_cfg.get("reward") if isinstance(weekly_cfg.get("reward"), dict) else {}
    if not isinstance(reward, dict):
        reward = {}
    normalized_reward: Dict[str, int] = {}
    for k in ("wood", "clay", "iron", "food"):
        try:
            normalized_reward[k] = int(reward.get(k) or 0)
        except (ValueError, TypeError):
            normalized_reward[k] = 0

    state = load_weekly_rewards_state(workdir)
    claims = state.get("claims") if isinstance(state.get("claims"), dict) else {}
    claim_key = f"{pid}:{week_id}"
    claimed = claim_key in claims

    return {
        "enabled": True,
        "schema": "weekly_quest_v1",
        "title": str(weekly_cfg.get("title") or "Weekly Chest"),
        "description": str(weekly_cfg.get("description") or "Earn points all week and claim a chest."),
        "week_id": int(week_id),
        "progress": int(points),
        "target": int(target),
        "parts": parts,
        "weights": weights,
        "reward": normalized_reward,
        "claimed": bool(claimed),
    }


def claim_weekly_reward(
    workdir: str,
    *,
    player_id: str,
    client_request_id: str,
) -> Dict[str, Any]:
    pid = str(player_id or "").strip()
    if not pid:
        return {"ok": False, "error": "missing_player_id"}

    crid = str(client_request_id or "").strip()
    if not crid:
        return {"ok": False, "error": "missing_client_request_id"}

    # Ensure enabled and progress reached.
    status = compute_weekly_quest_status(workdir, player_id=pid)
    if not status.get("enabled"):
        return {"ok": False, "error": "weekly_v1_not_enabled"}
    if status.get("error"):
        return {"ok": False, "error": "weekly_status_failed", "detail": status.get("error")}

    week_id = int(status.get("week_id") or 0)
    progress = int(status.get("progress") or 0)
    target = int(status.get("target") or 0)
    if progress < target:
        return {"ok": False, "error": "weekly_not_ready", "progress": progress, "target": target}

    # Idempotence: weekly_rewards.json
    state = load_weekly_rewards_state(workdir)
    claims = state.get("claims") if isinstance(state.get("claims"), dict) else {}
    claim_key = f"{pid}:{week_id}"
    if claim_key in claims:
        existing = claims.get(claim_key) if isinstance(claims.get(claim_key), dict) else {}
        return {
            "ok": True,
            "applied": True,
            "idempotent": True,
            "week_id": week_id,
            "reward": existing.get("reward", status.get("reward", {})),
        }

    # Queue command (truth mutation via tick loop)
    try:
        # Writer lives in game/client_writer.py (not in commands). Importing
        # from the wrong module breaks the API endpoint and causes test servers
        # to disconnect.
        from game.client_writer import write_command
        from game.client_writer import WriterError

        res = write_command(
            workdir=workdir,
            player_id=pid,
            command_type="CLAIM_WEEKLY_REWARD",
            payload={},
            client_request_id=crid,
        )
    except WriterError as e:
        return {"ok": False, "error": "command_write_failed", "detail": e.code}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError) as e:
        return {"ok": False, "error": "command_write_exception", "detail": str(e)}

    # Record claim for idempotence. Reward is recorded as the configured amounts for this week.
    claims[claim_key] = {
        "tick": int(res.get("tick") or 0) if isinstance(res, dict) else 0,
        "reward": status.get("reward", {}),
        "client_request_id": crid,
    }
    state["claims"] = claims
    save_weekly_rewards_state(workdir, state)

    return {
        "ok": True,
        "queued": True,
        "applied": False,
        "week_id": week_id,
        "reward": status.get("reward", {}),
    }
