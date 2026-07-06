"""Progress Pressure SSOT (v1).

Purpose:
  Detect stagnation / pressure situations deterministically (no gamification randomness)
  and provide reason codes + optional suggested action override.

NO-LEAK:
  This module must not introduce any POI info beyond what other SSOT outputs already
  provide (e.g., map_guidance derives only from scanned/seen state).

READ-ONLY:
  Must not mutate SSOT.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps
from game.mvp.activity import _activity_index_path
from game.mvp.status_cli import _load_items_fungible_for_player


class ProgressPressureContractError(RuntimeError):
    pass


@dataclass(frozen=True)
class _Pressure:
    level: str
    reasons: Tuple[str, ...]
    suggested_action_override: Optional[Dict[str, Any]]


def _as_int(x: Any, *, default: int = 0) -> int:
    try:
        return int(x)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        return int(default)


def _read_activity_last_tick(*, workdir: str, player_id: str) -> int:
    """Best-effort read of activity_index per player.

    Contract: never raises broad exceptions; on invalid/missing index returns 0.
    """
    ip = _activity_index_path(str(workdir))
    if not ip.exists():
        return 0
    try:
        doc = json.loads(ip.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0
    if not isinstance(doc, dict):
        return 0
    per = doc.get("per_player")
    if not isinstance(per, dict):
        return 0
    rec = per.get(str(player_id))
    if not isinstance(rec, dict):
        return 0
    return _as_int(rec.get("last_tick"), default=0)


def _is_storage_full(*, production_hint: Dict[str, Any]) -> bool:
    cur = production_hint.get("current") if isinstance(production_hint.get("current"), dict) else {}
    caps = production_hint.get("caps") if isinstance(production_hint.get("caps"), dict) else {}
    if not isinstance(cur, dict) or not isinstance(caps, dict):
        return False
    for rk in ("wood", "clay", "iron", "food"):
        c = _as_int(cur.get(rk), default=0)
        cap = _as_int(caps.get(rk), default=0)
        if cap > 0 and c >= cap:
            return True
    return False


def _panel_has_active_job(*, village_panel: Dict[str, Any]) -> bool:
    secs = village_panel.get("sections") if isinstance(village_panel.get("sections"), list) else []
    for s in secs:
        if not isinstance(s, dict):
            continue
        a = s.get("active")
        if isinstance(a, dict) and bool(a.get("active")):
            return True
    return False


def _panel_research_available(*, village_panel: Dict[str, Any]) -> bool:
    secs = village_panel.get("sections") if isinstance(village_panel.get("sections"), list) else []
    for s in secs:
        if not isinstance(s, dict):
            continue
        if str(s.get("kind") or "") != "research":
            continue
        a = s.get("active")
        if isinstance(a, dict) and bool(a.get("active")):
            return False
        opts = s.get("options") if isinstance(s.get("options"), list) else []
        for o in opts:
            if isinstance(o, dict) and bool(o.get("can_start")):
                return True
        return False
    return False


def _player_has_dungeon_key(*, workdir: str, player_id: str) -> bool:
    wd = Path(str(workdir))
    keys = _load_items_fungible_for_player(wd, player_id=str(player_id))
    for item_id, qty in sorted(keys.items(), key=lambda kv: str(kv[0])):
        if not isinstance(item_id, str):
            continue
        if "key/dungeon" in item_id and _as_int(qty, default=0) > 0:
            return True
    return False


def compute_progress_pressure_v1(
    *,
    workdir: str,
    tick: int,
    player_id: str,
    player_doc: Dict[str, Any],
    village_panel: Optional[Dict[str, Any]],
    map_guidance: Optional[Dict[str, Any]],
    stagnation_ticks: int = 20,
) -> Dict[str, Any]:
    """Compute deterministic progress pressure.

    Contract highlights:
      - If any job is active: return level="none" (pressure null).
      - Reasons are deterministic and sorted.
      - suggested_action_override only references an action that is can_start==True
        (we reuse panel.suggested_action which already enforces that).
    """

    if not isinstance(player_doc, dict):
        raise ProgressPressureContractError("player_doc_invalid")
    if village_panel is not None and not isinstance(village_panel, dict):
        raise ProgressPressureContractError("village_panel_invalid")
    if map_guidance is not None and not isinstance(map_guidance, dict):
        raise ProgressPressureContractError("map_guidance_invalid")

    panel = village_panel
    if panel is not None and _panel_has_active_job(village_panel=panel):
        return {"schema": "progress_pressure_v1", "level": "none", "reasons": [], "suggested_action_override": None}

    last_tick = _read_activity_last_tick(workdir=str(workdir), player_id=str(player_id))
    now_tick = _as_int(tick, default=0)
    dt = int(now_tick) - int(last_tick)
    dt = int(dt) if int(dt) > 0 else 0
    stale = dt >= max(1, int(stagnation_ticks))

    reasons: list[str] = []

    if panel is not None:
        prod = panel.get("production") if isinstance(panel.get("production"), dict) else None
        if isinstance(prod, dict) and _is_storage_full(production_hint=prod):
            reasons.append("PRESSURE_STORAGE_FULL")
        if stale:
            reasons.append("PRESSURE_STAGNATION")
            if _panel_research_available(village_panel=panel):
                reasons.append("PRESSURE_RESEARCH_AVAILABLE")

    # Dungeon key pressure: deterministic and fail-closed.
    # - If a dungeon is already recommended and the player is stagnant => PRESSURE_UNUSED_KEY
    # - If the player has a key but no scanned dungeon exists yet (guidance==expedition) => PRESSURE_FIND_DUNGEON
    # This avoids false positives while still nudging the player toward the loop.
    if stale and _player_has_dungeon_key(workdir=str(workdir), player_id=str(player_id)):
        if isinstance(map_guidance, dict) and map_guidance.get("schema") == "map_guidance_v1":
            rt = map_guidance.get("recommended_target")
            if isinstance(rt, dict):
                kind = str(rt.get("kind") or "")
                if kind == "dungeon":
                    reasons.append("PRESSURE_UNUSED_KEY")
                elif kind == "expedition":
                    # Player has a dungeon key but has not scanned any dungeon yet.
                    # Fail-closed: only trigger when scanned_tiles is explicitly empty.
                    st = player_doc.get("scanned_tiles")
                    if isinstance(st, list) and len(st) == 0:
                        reasons.append("PRESSURE_FIND_DUNGEON")

    reasons = sorted(set([r for r in reasons if isinstance(r, str) and r]))

    level = "none"
    if reasons:
        level = "low" if len(reasons) == 1 else "medium" if len(reasons) == 2 else "high"
        if "PRESSURE_STORAGE_FULL" in reasons and "PRESSURE_STAGNATION" in reasons:
            level = "high"

    override: Optional[Dict[str, Any]] = None
    if panel is not None and level in {"medium", "high"}:
        sa = panel.get("suggested_action")
        if isinstance(sa, dict):
            # must reference can_start True; enforced upstream, but re-check minimally
            cta = sa.get("cta")
            if isinstance(cta, dict) and isinstance(cta.get("payload"), dict) and isinstance(cta.get("command_type"), str):
                override = {
                    "kind": str(sa.get("kind") or ""),
                    "key": str(sa.get("key") or ""),
                    "cta": {"command_type": str(cta.get("command_type") or ""), "payload": dict(cta.get("payload") or {})},
                }

    out = {
        "schema": "progress_pressure_v1",
        "level": str(level),
        "reasons": reasons,
        "suggested_action_override": override,
    }
    # Canonicalize internal stability (not required for API, but helps tests diffs)
    _ = canonical_dumps(out)
    return out
