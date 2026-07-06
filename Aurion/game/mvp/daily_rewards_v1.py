"""Daily Rewards v1: Idempotent daily reward claim system.

SSOT for daily reward claims, ensuring one claim per player per day.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps

from game.mvp.daily_quests_v2 import compute_daily_quests
from game.mvp.metrics import day_id_from_tick
from game.mvp.world_config import load_world_config


def _read_json(p: Path, default: Any) -> Any:
    """Read JSON file with fallback."""
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _write_json_atomic(p: Path, obj: Any) -> None:
    """Write JSON atomically."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    try:
        tmp.write_text(canonical_dumps(obj), encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)


def load_daily_rewards_state(workdir: str) -> Dict[str, Any]:
    """Load daily rewards claim state."""
    wd = Path(workdir)
    return _read_json(wd / "daily_rewards.json", {"schema": "daily_rewards_v1", "claims": {}})


def save_daily_rewards_state(workdir: str, state: Dict[str, Any]) -> None:
    """Save daily rewards claim state."""
    wd = Path(workdir)
    _write_json_atomic(wd / "daily_rewards.json", state)


def claim_daily_reward(
    workdir: str,
    *,
    player_id: str,
    client_request_id: str,
) -> Dict[str, Any]:
    """Claim daily reward (idempotent, SSOT).

    Args:
        workdir: Game workdir
        player_id: Player ID
        client_request_id: Client request ID for idempotence

    Returns:
        Result dict with:
            - ok: bool
            - applied: bool (if reward was applied)
            - queued: bool (if command was queued)
            - idempotent: bool (if already claimed)
            - reward: dict (reward amounts)
            - day_id: int
            - error: str (if error)
    """
    pid = str(player_id or "").strip()
    if not pid:
        return {"ok": False, "error": "missing_player_id"}

    crid = str(client_request_id or "").strip()
    if not crid:
        return {"ok": False, "error": "missing_client_request_id"}

    # Load world to get current tick
    wd = Path(workdir)
    world_path = wd / "world.json"
    try:
        world_doc = json.loads(world_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"ok": False, "error": "world_load_failed"}

    tick = int(world_doc.get("tick") or 0)
    day_id = day_id_from_tick(workdir, tick=tick)

    # Check if v2 is enabled
    cfg = load_world_config(workdir)
    daily_cfg = cfg.get("daily") if isinstance(cfg.get("daily"), dict) else {}
    if not isinstance(daily_cfg, dict):
        daily_cfg = {}

    v2_enabled = bool(daily_cfg.get("v2_enabled", False))
    if not v2_enabled:
        return {"ok": False, "error": "daily_v2_not_enabled"}

    # Compute daily quests
    quests_result = compute_daily_quests(workdir, player_id=pid)
    if not quests_result.get("ok"):
        return {"ok": False, "error": "quests_compute_failed", "detail": quests_result.get("error")}

    if quests_result.get("enabled") is False:
        return {"ok": False, "error": "daily_v2_not_enabled"}

    items = quests_result.get("items", [])
    if not isinstance(items, list):
        items = []

    # Check if all quests are done
    all_done = all(item.get("done", False) for item in items)
    if not all_done:
        return {"ok": False, "error": "not_all_quests_done", "items": items}

    # Load claim state
    state = load_daily_rewards_state(workdir)
    claims = state.get("claims", {})
    if not isinstance(claims, dict):
        claims = {}
        state["claims"] = claims

    # Idempotence key: <player_id>:<day_id>
    claim_key = f"{pid}:{day_id}"
    existing_claim = claims.get(claim_key)

    if existing_claim is not None:
        # Already claimed - return idempotent result
        existing_reward = existing_claim.get("reward", {})
        return {
            "ok": True,
            "idempotent": True,
            "reward": existing_reward,
            "day_id": day_id,
            "claimed_at_tick": existing_claim.get("tick", 0),
        }

    # Get reward from config
    reward = daily_cfg.get("reward")
    if not isinstance(reward, dict):
        reward = {"wood": 40, "clay": 40}

    # Normalize reward (ensure all resource types are int)
    normalized_reward: Dict[str, Any] = {}
    for k in ["wood", "clay", "iron", "food"]:
        normalized_reward[k] = int(reward.get(k) or 0)

    # Optional score_bonus
    score_bonus = int(daily_cfg.get("score_bonus") or 0)
    if score_bonus > 0:
        normalized_reward["score_bonus"] = score_bonus

    # Apply progression guard penalty (if enabled)
    try:
        prog_cfg = cfg.get("progression_guard") if isinstance(cfg.get("progression_guard"), dict) else {}
        if bool(prog_cfg.get("enabled")):
            from game.mvp.progression_guard_v1 import get_penalty_multiplier
            penalty_mult = get_penalty_multiplier(workdir, player_id=pid, activity_type="daily_reward")
            # Apply penalty as multiplier to all resources
            for k in ["wood", "clay", "iron", "food"]:
                normalized_reward[k] = (normalized_reward[k] * penalty_mult) // 1000
            # Score bonus is not penalized (keep as is)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Best-effort: don't fail claim if guard check fails
        _ = e  # Explicitly acknowledge exception

    # Queue command (truth mutation via tick loop)
    try:
        from game.mvp.commands import write_command
        from game.mvp.commands import WriterError

        res = write_command(
            workdir=workdir,
            player_id=pid,
            command_type="CLAIM_DAILY_REWARD",
            payload={},
            client_request_id=crid,
        )
    except WriterError as e:
        return {"ok": False, "error": "command_write_failed", "detail": e.code}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError) as e:
        return {"ok": False, "error": "command_write_exception", "detail": str(e)}

    # Record claim (idempotence tracking)
    claims[claim_key] = {
        "tick": tick,
        "reward": normalized_reward,
        "client_request_id": crid,
    }
    state["claims"] = claims
    save_daily_rewards_state(workdir, state)

    return {
        "ok": True,
        "applied": False,  # Will be applied by tick_runner
        "queued": True,
        "idempotent": False,
        "reward": normalized_reward,
        "day_id": day_id,
        "client_request_id": crid,
    }
