from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


def _as_int(x: Any, default: int) -> int:
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, int):
        return int(x)
    if isinstance(x, str) and x.strip().lstrip("-").isdigit():
        return int(x)
    return int(default)


def _as_str(x: Any, default: str) -> str:
    if isinstance(x, str):
        return x
    return str(default)


def _sorted_unique_str_list(xs: Any) -> list[str]:
    if not isinstance(xs, list):
        return []
    out: list[str] = []
    for v in xs:
        if isinstance(v, str):
            out.append(v)
    return sorted(set(out))


def build_constitution_snapshot_v1(*, workdir: str, world: Dict[str, Any], tick: int) -> Dict[str, Any]:
    """Build a deterministic constitution snapshot for a running season.

    This snapshot captures DAO-relevant law knobs and victory conditions.
    It is intended for auditability and to make mid-season rule changes explicit.
    """

    wd = Path(workdir)
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    season = world.get("season") if isinstance(world.get("season"), dict) else {}

    # Load world config (constitutions / victory mode are defined there).
    cfg: Dict[str, Any] = {}
    cfg_path = wd / "world_config.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    season_cfg = cfg.get("season") if isinstance(cfg.get("season"), dict) else {}
    victory_cfg = season_cfg.get("victory") if isinstance(season_cfg.get("victory"), dict) else {}
    dao_cfg = cfg.get("dao") if isinstance(cfg.get("dao"), dict) else {}

    # Strict allowlist of knobs that materially change gameplay or payouts.
    law_params: Dict[str, Any] = {
        # World Events laws
        "world_events_enabled": _as_int(params.get("world_events_enabled"), 0),
        "world_events_calendar_enabled": _as_int(params.get("world_events_calendar_enabled"), 0),
        "world_events_cycle_ticks": _as_int(params.get("world_events_cycle_ticks"), 0),
        "world_events_allowed_ids": _sorted_unique_str_list(params.get("world_events_allowed_ids")),
        "world_events_window_start_offset_ticks": _as_int(params.get("world_events_window_start_offset_ticks"), 0),
        "world_events_window_end_offset_ticks": _as_int(params.get("world_events_window_end_offset_ticks"), 0),
        # Conquest / war knobs
        "war_capture_tile_points": _as_int(params.get("war_capture_tile_points"), 0),
        "capture_tile_cooldown_ticks": _as_int(params.get("capture_tile_cooldown_ticks"), 0),
        # Dominance knobs
        "dominance_enabled": _as_int(params.get("dominance_enabled"), 0),
        "dominance_capture_tile_points": _as_int(params.get("dominance_capture_tile_points"), 0),
        "dominance_win_threshold": _as_int(params.get("dominance_win_threshold"), 0),
        # Anti-grief / pacing knobs
        "newbie_shield_ticks": _as_int(params.get("newbie_shield_ticks"), 0),
        "attack_cooldown_ticks": _as_int(params.get("attack_cooldown_ticks"), 0),
        # Public exports (meta)
        "public_leaderboards_enabled": _as_int(params.get("public_leaderboards_enabled"), 0),
        "public_timeline_bucket_ticks": _as_int(params.get("public_timeline_bucket_ticks"), 0),
        # Ops proofs
        "season_lock_enabled": _as_int(params.get("season_lock_enabled"), 0),
    }

    snapshot: Dict[str, Any] = {
        "schema": "constitution_snapshot_v1",
        "season_id": _as_str(season.get("season_id"), "S1"),
        "start_tick": _as_int(season.get("start_tick"), 0),
        "snapshot_tick": int(tick),
        "laws": {
            "world_params": law_params,
            "victory": {
                "mode": _as_str(victory_cfg.get("mode"), ""),
                "target_score": _as_int(victory_cfg.get("target_score"), 0),
            },
            "dao_guardrails": {
                "enforce_constitution": bool(dao_cfg.get("enforce_constitution") is True),
                "allowed_types": _sorted_unique_str_list(dao_cfg.get("allowed_types")),
                "enact_delay_ticks": _as_int(dao_cfg.get("enact_delay_ticks"), 0),
                "require_next_season": bool(dao_cfg.get("require_next_season") is True),
            },
        },
    }
    return snapshot


def write_constitution_snapshot_v1(*, workdir: str, world: Dict[str, Any], tick: int, write_json) -> Optional[Dict[str, Any]]:
    """Write constitution snapshot + proof to ops/ (canonical JSON).

    Returns the snapshot dict when written, otherwise None.
    """

    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    sid = str(season.get("season_id") or "S1")
    if not sid:
        sid = "S1"

    snapshot = build_constitution_snapshot_v1(workdir=workdir, world=world, tick=tick)

    from aurion_core.canonical_json import canonical_hash

    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    snap_path = ops / f"constitution_snapshot_{sid}.json"
    proof_path = ops / f"constitution_snapshot_proof_{sid}.json"

    write_json(snap_path, snapshot)
    write_json(proof_path, {"schema": "constitution_snapshot_proof_v1", "season_id": sid, "hash": canonical_hash(snapshot)})
    return snapshot
