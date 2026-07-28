from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.server
import json
import mimetypes
import os
import re
import socket
import socketserver
import threading
import time
from contextvars import ContextVar
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from clients.game_api.service_layers.ops_policy import RateLimiter, load_protected_endpoints, vs_is_hidden
from clients.game_api.ops_signals import ops_warn
from clients.game_api.refusal_explain import explain_refusal
from clients.game_api.player_copy import build_last_action_player_copy
from aurion_core.canonical_json import canonical_dumps
from aurion_core.schema_registry import ensure_schema_version, validate_doc
from game.mvp.production_engine import ProductionContractError, compute_production, compute_production_breakdown
from game.mvp.map_guidance import MapGuidanceContractError, compute_map_guidance_v1
from game.mvp.progress_pressure import ProgressPressureContractError, compute_progress_pressure_v1
from game.mvp.tick_runner import CANONICAL_UNITS_ORDER


class VillagePanelContractError(Exception):
    """Fail-fast error for village_panel_v1 contract violations."""


class VillagePanelSuggestedActionError(Exception):
    """Fail-fast error for village_panel suggested_action contract violations."""


class VillagePanelNextActionError(Exception):
    """Fail-fast error for village_panel next_action contract violations."""


class VillagePanelSectionError(Exception):
    """Fail-closed error for a single panel section builder."""


class VillagePanelPvpError(Exception):
    """Fail-fast error for village_panel PvP section contract violations."""


def _stable_hash_tile_id_int(*, tile_id: str) -> int:
    """Deterministic stable hash for tile_id sorting.

    Never uses Python's hash() (salted). Uses sha256 over UTF-8 tile_id.
    """
    tid = str(tile_id or "").strip()
    if not tid:
        return 0
    hx = hashlib.sha256(tid.encode("utf-8")).hexdigest()
    return int(hx[:16], 16)


def _deterministic_first_owned_village_id(*, villages_doc: Dict[str, Any], player_id: str) -> str:
    vmap = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
    for vid in sorted(vmap.keys(), key=lambda x: str(x)):
        v = vmap.get(vid)
        if not isinstance(v, dict):
            continue
        if str(v.get("owner_id") or "") != str(player_id):
            continue
        return str(vid)
    return ""


def _deterministic_min_troops_payload(*, v: Dict[str, Any], cap: int) -> Dict[str, int]:
    """Pick a deterministic minimal troop package (MVP).

    Rule:
      - choose first unit key in CANONICAL_UNITS_ORDER with count>0
      - send min(count, cap)
    """
    if cap <= 0:
        raise ValueError("cap must be positive")
    troops = v.get("troops") if isinstance(v.get("troops"), dict) else {}
    for uk in CANONICAL_UNITS_ORDER:
        try:
            n = int(troops.get(uk) or 0)
        except (OSError, ValueError, TypeError):
            n = 0
        if n > 0:
            return {str(uk): int(min(int(n), int(cap)))}
    return {}


def build_village_panel_section_pvp_v1(*, work_root: Path, player_id: str, village_id: str) -> Dict[str, Any]:
    """Build a deterministic PvP section for the village panel."""
    if not isinstance(work_root, Path):
        raise VillagePanelPvpError("work_root_invalid")
    if not str(player_id).strip():
        raise VillagePanelPvpError("player_id_missing")
    if not str(village_id).strip():
        raise VillagePanelPvpError("village_id_missing")

    out: Dict[str, Any] = {
        "kind": "pvp",
        "schema": "village_panel_pvp_v1",
        "title": "PvP",
        "human_hint": "Raid nearby villages.",
        "targets": [],
    }

    try:
        villages_doc = json.loads((work_root / "villages.json").read_text(encoding="utf-8"))
        occ_doc = json.loads((work_root / "occupied_tiles.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return out

    vmap = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
    occ_map = occ_doc.get("occupied") if isinstance(occ_doc.get("occupied"), dict) else {}

    vv = vmap.get(str(village_id))
    if not isinstance(vv, dict) or str(vv.get("owner_id") or "") != str(player_id):
        return out

    troops = _deterministic_min_troops_payload(v=vv, cap=5)

    cand: list[Dict[str, Any]] = []
    for k in sorted(occ_map.keys(), key=lambda x: str(x)):
        vid = occ_map.get(k)
        if not vid:
            continue
        tv = vmap.get(str(vid))
        if not isinstance(tv, dict):
            continue
        owner = str(tv.get("owner_id") or "")
        if not owner or owner == str(player_id):
            continue
        try:
            x_s, y_s = str(k).split(",", 1)
            x = int(x_s)
            y = int(y_s)
        except (OSError, ValueError, TypeError):
            continue
        cand.append({"to_village_id": str(vid), "owner_id": owner, "x": int(x), "y": int(y)})

    try:
        fx = int(vv.get("x") or 0)
        fy = int(vv.get("y") or 0)
    except (OSError, ValueError, TypeError):
        fx, fy = 0, 0
    cand.sort(key=lambda r: (abs(int(r.get("x") or 0) - int(fx)) + abs(int(r.get("y") or 0) - int(fy)), str(r.get("to_village_id") or "")))

    targets: list[Dict[str, Any]] = []
    for r in cand[:3]:
        to_vid = str(r.get("to_village_id") or "")
        if not to_vid:
            continue
        can_start = bool(troops)
        tgt: Dict[str, Any] = {
            "schema": "pvp_target_v1",
            "to_village_id": to_vid,
            "x": int(r.get("x") or 0),
            "y": int(r.get("y") or 0),
            "can_start": bool(can_start),
            "human_hint": f"Raid village {to_vid} at ({int(r.get('x') or 0)}, {int(r.get('y') or 0)})." if can_start else "Raid unavailable: no troops in this village.",
        }
        if can_start:
            payload = {
                "from_village_id": str(village_id),
                "to_village_id": to_vid,
                "troops": dict(troops),
                "mode": "RAID",
                "intent": "raid",
            }
            tgt["cta"] = {"command_type": "ATTACK", "payload_b64": _b64_json_canonical(payload=payload)}
        targets.append(tgt)
    out["targets"] = targets
    if not targets:
        out["human_hint"] = "Raid unavailable: no eligible targets."
    elif not troops:
        out["human_hint"] = "Raid unavailable: no troops in this village."
    return out


def _load_battle_tactics_catalog_v1(*, repo_root: Path) -> Dict[str, Any]:
    """Load battle tactics catalog from repo content.

    Fail-closed: return minimal catalog with a safe defense default.
    """
    p = repo_root / "game" / "content" / "battle" / "tactics_v1.json"
    try:
        obj = _read_json_file(p)
    except (OSError, UnicodeDecodeError, ValueError):
        obj = {}
    if not isinstance(obj, dict):
        obj = {}
    if not isinstance(obj.get("tactics"), dict):
        obj["tactics"] = {}
    if not isinstance(obj.get("defaults"), dict):
        obj["defaults"] = {"attacker": "AGGRESSIVE_PUSH", "defender": "FORTIFY_DELAY"}
    return obj


def _allowed_tactics_by_tag_v1(*, tactics_catalog: Dict[str, Any], tag: str) -> List[str]:
    tactics_map = tactics_catalog.get("tactics") if isinstance(tactics_catalog.get("tactics"), dict) else {}
    out: List[str] = []
    if isinstance(tactics_map, dict):
        for k in sorted([x for x in tactics_map.keys() if isinstance(x, str)]):
            v = tactics_map.get(k)
            if not isinstance(v, dict):
                continue
            tags = v.get("tags")
            if isinstance(tags, list) and tag in [str(x) for x in tags]:
                out.append(str(k))
    return out


def _baseline_attacker_tactics_ui_v1(*, allowed_attack: list[str]) -> list[str]:
    """Return deterministic attacker tactics for UI.

    Contract: first two tactics are always the baseline pair (legacy-compatible).
    """
    out: list[str] = ["AGGRESSIVE_PUSH", "FORTIFY_DELAY"]
    for t in [str(x) for x in allowed_attack]:
        if t not in out:
            out.append(t)
        if len(out) >= 3:
            break
    return out



def _tactic_effect_summary_v1(*, tactics_catalog: Dict[str, Any], tactic_id: str) -> str:
    tactics_map = tactics_catalog.get('tactics') if isinstance(tactics_catalog.get('tactics'), dict) else {}
    cfg = tactics_map.get(str(tactic_id)) if isinstance(tactics_map, dict) else None
    if not isinstance(cfg, dict):
        return ''
    pm = cfg.get('phase_mods') if isinstance(cfg.get('phase_mods'), dict) else {}
    dmg = []
    df = []
    for ph in sorted([k for k in pm.keys() if isinstance(k, str)]):
        mods = pm.get(ph)
        if not isinstance(mods, dict):
            continue
        try:
            dmg.append(float(mods.get('damage_mult', 1.0)))
        except (OSError, ValueError, TypeError):
            dmg.append(1.0)
        try:
            df.append(float(mods.get('defense_mult', 1.0)))
        except (OSError, ValueError, TypeError):
            df.append(1.0)
    if not dmg:
        dmg = [1.0]
    if not df:
        df = [1.0]
    dmg_avg = sum(dmg) / float(len(dmg))
    df_avg = sum(df) / float(len(df))
    dmg_pct = int(round((dmg_avg - 1.0) * 100.0))
    df_pct = int(round((df_avg - 1.0) * 100.0))
    parts = []
    if dmg_pct != 0:
        parts.append(('+' if dmg_pct > 0 else '') + str(dmg_pct) + '% dmg')
    if df_pct != 0:
        parts.append(('+' if df_pct > 0 else '') + str(df_pct) + '% def')
    return ', '.join(parts)


def _tactic_effect_breakdown_ui_v1(*, tactics_catalog: Dict[str, Any], tactic_id: str) -> list[dict]:
    """Deterministic tactic breakdown for UI preview.

    Output is a list of per-phase dicts with:
      - phase
      - damage_mult
      - defense_mult
      - morale_mult
      - morale_shift (signed percent)
    """
    tactics_map = tactics_catalog.get('tactics') if isinstance(tactics_catalog.get('tactics'), dict) else {}
    cfg = tactics_map.get(str(tactic_id)) if isinstance(tactics_map, dict) else None
    if not isinstance(cfg, dict):
        return []
    pm = cfg.get('phase_mods') if isinstance(cfg.get('phase_mods'), dict) else {}
    out: list[dict] = []
    if isinstance(pm, dict):
        for ph in sorted([k for k in pm.keys() if isinstance(k, str)]):
            mods = pm.get(ph)
            if not isinstance(mods, dict):
                continue
            try:
                dmg = float(mods.get('damage_mult', 1.0))
            except (OSError, ValueError, TypeError):
                dmg = 1.0
            try:
                df = float(mods.get('defense_mult', 1.0))
            except (OSError, ValueError, TypeError):
                df = 1.0
            try:
                morale = float(mods.get('morale_mult', 1.0))
            except (OSError, ValueError, TypeError):
                morale = 1.0
            morale_shift = int(round((float(morale) - 1.0) * 100.0))
            out.append(
                {
                    'phase': str(ph),
                    'damage_mult': float(dmg),
                    'defense_mult': float(df),
                    'morale_mult': float(morale),
                    'morale_shift': int(morale_shift),
                }
            )
    return out

def _baseline_defender_tactics_ui_v1(*, allowed_defense: list[str]) -> list[str]:
    """Return deterministic defender tactics for UI.

    Contract: first two tactics are always the baseline pair (legacy-compatible).
    """
    out: list[str] = ["FORTIFY_DELAY", "AGGRESSIVE_PUSH"]
    for t in [str(x) for x in allowed_defense]:
        if t not in out:
            out.append(t)
        if len(out) >= 4:
            break
    return out





def _default_defense_tactic_for_player_v1(*, players_doc: Dict[str, Any], player_id: str, allowed_defense: List[str]) -> str:
    """Return player's default defense tactic or deterministic fallback."""
    try:
        pmap = players_doc.get("players") if isinstance(players_doc.get("players"), dict) else {}
        pobj = pmap.get(str(player_id)) if isinstance(pmap, dict) else None
        tactic = str((pobj or {}).get("default_defense_tactic") or "").strip()
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError):
        tactic = ""
    if tactic and tactic in allowed_defense:
        return tactic
    # Fallback prefers catalog default if present.
    if allowed_defense:
        if "FORTIFY_DELAY" in allowed_defense:
            return "FORTIFY_DELAY"
        return allowed_defense[0]
    return "FORTIFY_DELAY"

def _b64_json_canonical(*, payload: Dict[str, Any]) -> str:
    """Deterministic base64(JSON) for UI CTA payloads."""
    s = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return base64.b64encode(s.encode("utf-8")).decode("ascii")



def _load_ui_reasons_catalog(*, repo_root: Path) -> Dict[str, str]:
    """Load UI reasons catalog (reason_code -> human_hint), fail-fast if invalid."""
    p = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    obj = _read_json_file(p)
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "ui_reasons_v1":
        raise VillagePanelContractError("village_panel_reasons_catalog_invalid")
    reasons = obj.get("reasons")
    if not isinstance(reasons, dict):
        raise VillagePanelContractError("village_panel_reasons_catalog_invalid")
    out: Dict[str, str] = {}
    for k in sorted([x for x in reasons.keys() if isinstance(x, str)]):
        v = reasons.get(k)
        # Support both legacy string hints and structured objects.
        if isinstance(v, str):
            out[str(k)] = str(v)
        elif isinstance(v, dict) and isinstance(v.get("hint"), str):
            out[str(k)] = str(v.get("hint"))
        else:
            out[str(k)] = ""
    return out


def _require_known_reasons(*, catalog: Dict[str, str], reasons: list[str]) -> list[str]:
    if not isinstance(catalog, dict):
        raise VillagePanelContractError("village_panel_reasons_catalog_invalid")
    out: list[str] = []
    for r in reasons:
        if not isinstance(r, str) or not r:
            continue
        if r not in catalog:
            raise VillagePanelContractError("village_panel_unknown_reason")
        out.append(r)
    return sorted(set(out))


def _fixed_cost_doc(cost: Any) -> Dict[str, int]:
    c = cost if isinstance(cost, dict) else {}
    out: Dict[str, int] = {}
    for rk in ("wood", "clay", "iron", "food"):
        try:
            out[rk] = int(c.get(rk) or 0)
        except (OSError, ValueError, TypeError):
            out[rk] = 0
        if int(out[rk]) < 0:
            raise VillagePanelContractError("village_panel_cost_negative")
    return out


def _remaining_ticks(*, tick: int, finish_tick: int) -> int:
    try:
        d = int(finish_tick) - int(tick)
    except (OSError, ValueError, TypeError):
        d = 0
    return int(d) if int(d) > 0 else 0


def build_village_panel_section_upgrade_v1(
    *,
    tick: int,
    village_id: str,
    village: Dict[str, Any],
    village_state_hint: Dict[str, Any],
    village_upgrade_options: Dict[str, Any] | None,
    reasons_catalog: Dict[str, str],
) -> Dict[str, Any]:
    """Build upgrade section. Raises VillagePanelSectionError to omit section."""
    if not isinstance(village_upgrade_options, dict) or str(village_upgrade_options.get("schema") or "") != "village_upgrade_options_v1":
        raise VillagePanelSectionError("upgrade_options_missing")
    opts_in = village_upgrade_options.get("options")
    if not isinstance(opts_in, list):
        raise VillagePanelSectionError("upgrade_options_invalid")

    up_state = village.get("upgrade") if isinstance(village.get("upgrade"), dict) else None
    # v401: always return an active doc with remaining_ticks (None when inactive)
    active_doc: Dict[str, Any] = {
        "active": False,
        "finish_tick": None,
        "remaining_ticks": None,
    }
    if isinstance(up_state, dict) and bool(up_state.get("active")):
        start_tick = int(up_state.get("start_tick") or 0)
        finish_tick = int(up_state.get("finish_tick") or 0)
        if int(finish_tick) < int(start_tick):
            raise VillagePanelContractError("village_panel_invariant_breaker")
        active_doc = {
            "active": True,
            "key": str(up_state.get("building_id") or ""),
            "source_tx_id": str(up_state.get("tx_id") or ""),
            "start_tick": int(start_tick),
            "finish_tick": int(finish_tick),
            "remaining_ticks": _remaining_ticks(tick=int(tick), finish_tick=int(finish_tick)),
        }

    opts_out: list[Dict[str, Any]] = []
    for it in opts_in:
        if not isinstance(it, dict):
            continue
        key = str(it.get("building_id") or "")
        duration = int(it.get("duration_ticks") or 0)
        cost = _fixed_cost_doc(it.get("cost"))
        can_start = bool(it.get("allowed"))
        reasons = []
        if not can_start:
            br = it.get("blocked_reason")
            if isinstance(br, str) and br:
                reasons.append(br)
        # Fail-closed UX: disabled options must always carry a known reason.
        if (not can_start) and (len(reasons) == 0):
            reasons.append("build_blocked_generic")
        reasons = _require_known_reasons(catalog=reasons_catalog, reasons=reasons)
        human_hint = None
        if len(reasons) > 0:
            code0 = str(reasons[0])
            hh = reasons_catalog.get(code0 or "")
            if isinstance(hh, str) and hh:
                human_hint = hh
            elif code0:
                human_hint = code0
        if (not can_start) and (not (isinstance(human_hint, str) and human_hint.strip())):
            human_hint = "Action is blocked."
        cta = None
        if bool(can_start):
            payload = {"village_id": str(village_id), "building_id": str(key)}
            cta = {
                "command_type": "VILLAGE_UPGRADE_START",
                "payload": payload,
                "payload_b64": _b64_json_canonical(payload=payload),
            }
        opts_out.append({
            "key": key,
            "duration_ticks": int(duration),
            "cost": cost,
            "can_start": bool(can_start),
            "reasons": reasons,
            "reason_codes": list(reasons),
            "human_hint": human_hint,
            "cta": cta,
        })
    opts_out = sorted(opts_out, key=lambda x: str(x.get("key") or ""))

    return {"kind": "upgrade", "active": active_doc, "options": opts_out}


def _legacy_build_enabled_for_panel(*, world: dict) -> bool:
    """Mirror tick_runner legacy BUILD allow knobs (env + world.params)."""
    try:
        disable_env = str(os.environ.get("AURION_DISABLE_LEGACY_BUILD", "0") or "0") == "1"
    except (TypeError, ValueError):
        disable_env = False
    try:
        allow_env = str(os.environ.get("AURION_ALLOW_LEGACY_BUILD", "0") or "0") == "1"
    except (TypeError, ValueError):
        allow_env = False

    params_allow = False
    try:
        wp = world.get("params") if isinstance(world, dict) else None
        if isinstance(wp, dict) and ("legacy_build_enabled" in wp):
            params_allow = bool(wp.get("legacy_build_enabled"))
    except (TypeError, KeyError):
        params_allow = False

    return (not disable_env) and (allow_env or params_allow)


def build_village_panel_section_build_v1(
    *,
    tick: int,
    village_id: str,
    village: Dict[str, Any],
    village_upgrade_options: Dict[str, Any] | None,
    reasons_catalog: Dict[str, str],
) -> Dict[str, Any]:
    """Build build section (canonical UI surface).

    Notes:
    - Legacy BUILD command is gated in tick_runner.
    - Panel section existence is not gated (tests rely on this).
    - CTA uses canonical command_type: VILLAGE_BUILD_START.
    """
    if not isinstance(village_upgrade_options, dict) or str(village_upgrade_options.get("schema") or "") != "village_upgrade_options_v1":
        raise VillagePanelSectionError("build_options_missing")
    opts_in = village_upgrade_options.get("options")
    if not isinstance(opts_in, list):
        raise VillagePanelSectionError("build_options_invalid")

    
    # Active/queue state (villages[vid].build_active + villages[vid].build_queue).
    # Keep backwards-compatible fields (key, remaining_ticks) for UI modules.
    active_doc = None
    queue_preview: list[Dict[str, Any]] = []

    bactive = village.get("build_active") if isinstance(village.get("build_active"), dict) else None
    bq = village.get("build_queue")
    if not isinstance(bq, list):
        bq = []

    if isinstance(bactive, dict):
        try:
            finish_tick = int(bactive.get("finish_tick") or 0)
        except (TypeError, ValueError):
            finish_tick = 0
        if bool(bactive.get("job_id")) and bool(bactive.get("building")) and int(finish_tick) > 0:
            active_doc = {
                "active": True,
                "job_id": str(bactive.get("job_id") or ""),
                "building_key": str(bactive.get("building") or ""),
                "to_level": int(bactive.get("level_to") or bactive.get("to_level") or 0),
                "finish_tick": int(finish_tick),
                "duration_ticks": int(bactive.get("duration_ticks") or 0),
                # Back-compat fields for UI: key + remaining_ticks.
                "key": str(bactive.get("building") or ""),
                "remaining_ticks": _remaining_ticks(tick=int(tick), finish_tick=int(finish_tick)),
            }

    # Queue preview: compute predicted finish ticks deterministically from SSOT ints only.
    base = int(tick)
    if isinstance(active_doc, dict) and bool(active_doc.get("active")):
        base = int(active_doc.get("finish_tick") or base)

    cum = int(base)
    n = 0
    for it in bq:
        if n >= 3:
            break
        if not isinstance(it, dict):
            continue
        bkey = str(it.get("building") or "")
        if not bkey:
            continue
        try:
            dur = int(it.get("duration_ticks") or 0)
        except (TypeError, ValueError):
            dur = 0
        try:
            lvl_to = int(it.get("to_level") or it.get("level_to") or 0)
        except (TypeError, ValueError):
            lvl_to = 0
        if dur <= 0 or lvl_to <= 0:
            continue
        cum = int(cum) + int(dur)
        queue_preview.append({
            "building_key": str(bkey),
            "level_to": int(lvl_to),
            "to_level": int(lvl_to),
            "duration_ticks": int(dur),
            "finish_tick": int(cum),
            "human_hint": f"Queued {str(bkey)} → L{int(lvl_to)} (finishes at tick {int(cum)})",
        })
        n += 1
# Note: villages[vid].upgrade is authoritative for upgrades; build_queue is compatibility view only.

    vbuild = village.get("buildings") if isinstance(village.get("buildings"), dict) else {}
    if not isinstance(vbuild, dict):
        vbuild = {}

    opts_out: list[Dict[str, Any]] = []
    for it in opts_in:
        if not isinstance(it, dict):
            continue
        bkey = str(it.get("building_id") or "")
        if not bkey:
            continue
        duration = int(it.get("duration_ticks") or 0)
        cost = _fixed_cost_doc(it.get("cost"))
        can_start = bool(it.get("allowed"))
        reasons = []
        if not can_start:
            br = it.get("blocked_reason")
            if isinstance(br, str) and br:
                reasons.append(br)
        # Fail-closed UX: disabled options must always carry at least one known reason.
        if (not can_start) and (len(reasons) == 0):
            reasons.append("build_blocked_generic")
        reasons = _require_known_reasons(catalog=reasons_catalog, reasons=reasons)

        current_level = int(vbuild.get(bkey) or 0)
        level_to = int(current_level) + 1

        human_hint = None
        if len(reasons) > 0:
            code0 = str(reasons[0])
            hh = reasons_catalog.get(code0 or "")
            if isinstance(hh, str) and hh:
                human_hint = hh
            elif code0:
                human_hint = code0

        # Fail-closed: if the option is disabled, human_hint must be non-empty.
        if (not can_start) and (not (isinstance(human_hint, str) and human_hint.strip())):
            human_hint = "Action is blocked."

        cta = None
        if bool(can_start):
            # v400 contract: payload contains only village_id + building
            payload = {"village_id": str(village_id), "building": str(bkey)}
            cta = {
                "command_type": "VILLAGE_BUILD_START",
                "payload": payload,
                "payload_b64": _b64_json_canonical(payload=payload),
            }

        opts_out.append({
            "key": bkey,
            "duration_ticks": int(duration),
            "cost": cost,
            "can_start": bool(can_start),
            "reasons": reasons,
            "reason_codes": list(reasons),
            "human_hint": human_hint,
            "cta": cta,
        })
    opts_out = sorted(opts_out, key=lambda x: str(x.get("key") or ""))

    # v407: If a build is already running, all options must be blocked (can_start False, cta None)
    # so UI can surface a deterministic "busy" hint.
    if isinstance(active_doc, dict) and bool(active_doc.get("active")):
        busy_finish = int(active_doc.get("finish_tick") or 0)
        busy_hint = f"Build in progress (finishes at tick {busy_finish})."
        for o in opts_out:
            if not isinstance(o, dict):
                continue
            o["can_start"] = False
            o["cta"] = None
            # Do not overwrite a more specific human_hint coming from blocked reasons.
            if not (isinstance(o.get("human_hint"), str) and str(o.get("human_hint") or "").strip()):
                o["human_hint"] = busy_hint

    # v401: include remaining_ticks (None when inactive)
    active: Dict[str, Any] = {
        "active": False,
        "job_id": None,
        "finish_tick": None,
        "remaining_ticks": None,
        "duration_ticks": None,
        "human_hint": None,
    }
    if isinstance(active_doc, dict) and bool(active_doc.get("active")):
        active = {
            "active": True,
            "job_id": str(active_doc.get("job_id") or ""),
            "finish_tick": int(active_doc.get("finish_tick") or 0),
            "building_key": str(active_doc.get("building_key") or ""),
            "to_level": int(active_doc.get("to_level") or 0),
            "duration_ticks": int(active_doc.get("duration_ticks") or 0),
            # Back-compat fields for UI modules
            "key": str(active_doc.get("key") or ""),
            "remaining_ticks": int(active_doc.get("remaining_ticks") or 0),
            "human_hint": f"Building {str(active_doc.get('building_key') or '')} → L{int(active_doc.get('to_level') or 0)} (finishes at tick {int(active_doc.get('finish_tick') or 0)})",
        }

    def _projected_effects_for_option(*, building_key: str) -> Dict[str, Any]:
        """Deterministic, minimal projection surface for UI.

        Projection is purely tick-based (no wall-clock, no randomness).
        Storage caps mirror production_engine cap steps.
        """
        b = str(building_key)
        if b == "warehouse":
            # production_engine: +200 cap per warehouse level (wood/clay/iron);
            # food cap follows resource cap (unless granary adds extra, gated elsewhere).
            return {"caps_delta": {"wood": 200, "clay": 200, "iron": 200, "food": 200}}
        if b == "granary":
            # production_engine (Sprint D): granary increases only food storage when buildings_d_enabled.
            # Panel projection exposes the delta surface; server-side truth still gates effect.
            return {"caps_delta": {"wood": 0, "clay": 0, "iron": 0, "food": 500}}
        return {"caps_delta": {"wood": 0, "clay": 0, "iron": 0, "food": 0}}

    # Attach deterministic projections to each option.
    for o in opts_out:
        if isinstance(o, dict):
            o["projected_effects"] = _projected_effects_for_option(building_key=str(o.get("key") or ""))

    return {"kind": "build", "schema": "village_panel_build_v2", "active": active, "queue_preview": queue_preview, "options": opts_out}


def build_village_panel_section_research_v1(
    *,
    tick: int,
    village_id: str,
    village: Dict[str, Any],
    village_state_hint: Dict[str, Any],
    reasons_catalog: Dict[str, str],
) -> Dict[str, Any]:
    rh = village_state_hint.get("research") if isinstance(village_state_hint.get("research"), dict) else None
    if not isinstance(rh, dict) or str(rh.get("schema") or "") != "research_hint_v1":
        raise VillagePanelSectionError("research_hint_missing")
    opts_in = rh.get("options")
    if not isinstance(opts_in, list):
        raise VillagePanelSectionError("research_hint_invalid")

    rs = village.get("research") if isinstance(village.get("research"), dict) else None
    # v401: always return an active doc with remaining_ticks (None when inactive)
    active_doc: Dict[str, Any] = {
        "active": False,
        "finish_tick": None,
        "remaining_ticks": None,
    }
    if isinstance(rs, dict) and bool(rs.get("active")):
        start_tick = int(rs.get("start_tick") or 0)
        finish_tick = int(rs.get("finish_tick") or 0)
        if int(finish_tick) < int(start_tick):
            raise VillagePanelContractError("village_panel_invariant_breaker")
        active_doc = {
            "active": True,
            "key": str(rs.get("research_key") or ""),
            "source_tx_id": str(rs.get("source_tx_id") or ""),
            "start_tick": int(start_tick),
            "finish_tick": int(finish_tick),
            "remaining_ticks": _remaining_ticks(tick=int(tick), finish_tick=int(finish_tick)),
        }

    opts_out: list[Dict[str, Any]] = []
    for it in opts_in:
        if not isinstance(it, dict):
            continue
        key = str(it.get("research_key") or "")
        duration = int(it.get("duration_ticks") or 0)
        cost = _fixed_cost_doc(it.get("cost"))
        can_start = bool(it.get("can_start"))
        reasons_in = it.get("reasons") if isinstance(it.get("reasons"), list) else []
        reasons = _require_known_reasons(catalog=reasons_catalog, reasons=[str(r) for r in reasons_in if isinstance(r, str)])
        human_hint = None
        if len(reasons) > 0:
            code0 = str(reasons[0])
            hh = reasons_catalog.get(code0 or "")
            if isinstance(hh, str) and hh:
                human_hint = hh
            elif code0:
                human_hint = code0
        cta = None
        if bool(can_start):
            payload = {"village_id": str(village_id), "research_key": str(key)}
            cta = {
                "command_type": "RESEARCH_START",
                "payload": payload,
                "payload_b64": _b64_json_canonical(payload=payload),
            }
        opts_out.append({
            "key": key,
            "duration_ticks": int(duration),
            "cost": cost,
            "can_start": bool(can_start),
            "reasons": reasons,
            "reason_codes": list(reasons),
            "human_hint": human_hint,
            "cta": cta,
        })
    opts_out = sorted(opts_out, key=lambda x: str(x.get("key") or ""))

    return {"kind": "research", "active": active_doc, "options": opts_out}


def build_village_panel_section_alchemy_v1(
    *,
    tick: int,
    village_id: str,
    village: Dict[str, Any],
    village_state_hint: Dict[str, Any],
    reasons_catalog: Dict[str, str],
) -> Dict[str, Any]:
    ah = village_state_hint.get("alchemy") if isinstance(village_state_hint.get("alchemy"), dict) else None
    if not isinstance(ah, dict) or str(ah.get("schema") or "") != "alchemy_hint_v1":
        raise VillagePanelSectionError("alchemy_hint_missing")
    opts_in = ah.get("options")
    if not isinstance(opts_in, list):
        raise VillagePanelSectionError("alchemy_hint_invalid")

    al = village.get("alchemy") if isinstance(village.get("alchemy"), dict) else None
    # v401: always return an active doc with remaining_ticks (None when inactive)
    active_doc: Dict[str, Any] = {
        "active": False,
        "finish_tick": None,
        "remaining_ticks": None,
    }
    if isinstance(al, dict) and bool(al.get("active")):
        start_tick = int(al.get("start_tick") or 0)
        finish_tick = int(al.get("finish_tick") or 0)
        if int(finish_tick) < int(start_tick):
            raise VillagePanelContractError("village_panel_invariant_breaker")
        active_doc = {
            "active": True,
            "key": str(al.get("recipe_id") or ""),
            "source_tx_id": str(al.get("source_tx_id") or ""),
            "start_tick": int(start_tick),
            "finish_tick": int(finish_tick),
            "remaining_ticks": _remaining_ticks(tick=int(tick), finish_tick=int(finish_tick)),
        }

    opts_out: list[Dict[str, Any]] = []
    for it in opts_in:
        if not isinstance(it, dict):
            continue
        key = str(it.get("recipe_id") or "")
        duration = int(it.get("duration_ticks") or 0)
        cost = _fixed_cost_doc(it.get("cost"))
        can_start = bool(it.get("can_start"))
        reasons_in = it.get("reasons") if isinstance(it.get("reasons"), list) else []
        reasons = _require_known_reasons(catalog=reasons_catalog, reasons=[str(r) for r in reasons_in if isinstance(r, str)])
        human_hint = None
        if len(reasons) > 0:
            code0 = str(reasons[0])
            hh = reasons_catalog.get(code0 or "")
            if isinstance(hh, str) and hh:
                human_hint = hh
            elif code0:
                human_hint = code0
        cta = None
        if bool(can_start):
            payload = {"village_id": str(village_id), "recipe_id": str(key)}
            cta = {
                "command_type": "ALCHEMY_COMBINE",
                "payload": payload,
                "payload_b64": _b64_json_canonical(payload=payload),
            }
        opts_out.append({
            "key": key,
            "duration_ticks": int(duration),
            "cost": cost,
            "can_start": bool(can_start),
            "reasons": reasons,
            "reason_codes": list(reasons),
            "human_hint": human_hint,
            "cta": cta,
        })
    opts_out = sorted(opts_out, key=lambda x: str(x.get("key") or ""))

    return {"kind": "alchemy", "active": active_doc, "options": opts_out}


def build_village_panel_v1(
    *,
    repo_root: Path,
    tick: int,
    village_id: str,
    village: Dict[str, Any],
    village_state_hint: Dict[str, Any],
    village_upgrade_options: Dict[str, Any] | None,
    legacy_build_enabled: bool,
) -> Dict[str, Any]:
    """Build village_panel_v1. Section failures are fail-closed."""
    reasons_catalog = _load_ui_reasons_catalog(repo_root=repo_root)
    prod = village_state_hint.get("production") if isinstance(village_state_hint.get("production"), dict) else None
    if not isinstance(prod, dict) or str(prod.get("schema") or "") != "production_hint_v2":
        raise VillagePanelSectionError("production_hint_missing")

    sections: list[Dict[str, Any]] = []
    # Deterministic order: upgrade, research, alchemy
    try:
        sections.append(build_village_panel_section_upgrade_v1(
            tick=int(tick),
            village_id=str(village_id),
            village=village,
            village_state_hint=village_state_hint,
            village_upgrade_options=village_upgrade_options,
            reasons_catalog=reasons_catalog,
        ))
    except VillagePanelSectionError:
        pass

    try:
        sections.append(build_village_panel_section_build_v1(
            tick=int(tick),
            village_id=str(village_id),
            village=village,
            village_upgrade_options=village_upgrade_options,
            reasons_catalog=reasons_catalog,
        ))
    except VillagePanelSectionError:
        pass

    try:
        sections.append(build_village_panel_section_research_v1(
            tick=int(tick),
            village_id=str(village_id),
            village=village,
            village_state_hint=village_state_hint,
            reasons_catalog=reasons_catalog,
        ))
    except VillagePanelSectionError:
        pass

    try:
        sections.append(build_village_panel_section_alchemy_v1(
            tick=int(tick),
            village_id=str(village_id),
            village=village,
            village_state_hint=village_state_hint,
            reasons_catalog=reasons_catalog,
        ))
    except VillagePanelSectionError:
        pass

    # Root buildings projection for legacy/player contracts. This is read-only UI
    # surface; truth remains village["buildings"]. Deterministic key order.
    raw_buildings = village.get("buildings") if isinstance(village.get("buildings"), dict) else {}
    buildings = {str(k): int(raw_buildings.get(k) or 0) for k in sorted(raw_buildings.keys())} if isinstance(raw_buildings, dict) else {}

    # Validate deterministic sections order and options sorting is handled in each builder.
    return {
        "schema": "village_panel_v1",
        "tick": int(tick),
        "production": prod,
        "buildings": buildings,
        "sections": sections,
    }


def pick_suggested_action_v1(*, panel: Dict[str, Any]) -> Dict[str, Any] | None:
    """Pick a deterministic suggested action from a village panel.

    Priority order is fixed: upgrade -> build -> research -> alchemy.
    Only options with can_start==True are eligible.
    Busy sections (active.active==True) are skipped.
    """
    if not isinstance(panel, dict):
        raise VillagePanelSuggestedActionError("panel_not_dict")
    sections = panel.get("sections")
    if not isinstance(sections, list):
        raise VillagePanelSuggestedActionError("panel_sections_invalid")

    priority = ["upgrade", "build", "research", "alchemy"]

    # Map first occurrence of each kind.
    sec_map: Dict[str, Dict[str, Any]] = {}
    for s in sections:
        if not isinstance(s, dict):
            continue
        kind = str(s.get("kind") or "")
        if kind in priority and kind not in sec_map:
            sec_map[kind] = s

    for kind in priority:
        sec = sec_map.get(kind)
        if not isinstance(sec, dict):
            continue
        active = sec.get("active")
        if isinstance(active, dict) and bool(active.get("active")):
            continue
        opts = sec.get("options")
        if not isinstance(opts, list):
            continue
        for o in opts:
            if not isinstance(o, dict):
                continue
            if not bool(o.get("can_start")):
                continue
            cta = o.get("cta")
            if not isinstance(cta, dict):
                raise VillagePanelSuggestedActionError("suggested_cta_missing")
            cmd_type = str(cta.get("command_type") or "")
            if not cmd_type:
                raise VillagePanelSuggestedActionError("suggested_command_type_missing")
            payload = cta.get("payload")
            payload_b64 = cta.get("payload_b64")
            if isinstance(payload_b64, str) and payload_b64:
                pb64 = str(payload_b64)
            elif isinstance(payload, dict):
                pb64 = _b64_json_canonical(payload=payload)
            else:
                raise VillagePanelSuggestedActionError("suggested_payload_missing")
            key = str(o.get("key") or "")
            out_cta: Dict[str, Any] = {"command_type": cmd_type, "payload_b64": pb64}
            if isinstance(payload, dict):
                out_cta["payload"] = dict(payload)
            return {"kind": str(kind), "key": str(key), "cta": out_cta}
    return None


def build_village_panel_section_next_action_v1(*, panel: Dict[str, Any]) -> Dict[str, Any]:
    """Build a deterministic next_action section.

    Contract:
      - fail-closed: can_start==False -> cta is None
      - deterministic selection based only on panel content
      - never emits legacy BUILD; it only reuses canonical CTA from existing options
    """
    if not isinstance(panel, dict):
        raise VillagePanelNextActionError("panel_not_dict")
    sections = panel.get("sections")
    if not isinstance(sections, list):
        raise VillagePanelNextActionError("panel_sections_invalid")

    build_sec: Dict[str, Any] | None = None
    for s in sections:
        if isinstance(s, dict) and str(s.get("kind") or "") == "build":
            build_sec = s
            break

    # Default: no actionable CTA.
    out: Dict[str, Any] = {
        "kind": "next_action",
        "schema": "village_panel_next_action_v1",
        "title": "Next action",
        "human_hint": "No startable action available.",
        "can_start": False,
        "cta": None,
        "tactics_presets": [],
        "default_tactics": {"attacker": "AGGRESSIVE_PUSH", "defender": "FORTIFY_DELAY"},
        # New SSOT fields (v473): UI can render tactic picker + preview without guessing.
        "default_tactic": "AGGRESSIVE_PUSH",
        "tactic_preview_effects": [],
    }



    # Combat tactics presets (SSOT for UI). Projection-only; must never mutate truth.
    try:
        repo_root = Path(__file__).resolve().parents[3]
        tactics_catalog = _load_battle_tactics_catalog_v1(repo_root=repo_root)
        tactics_map = tactics_catalog.get('tactics') if isinstance(tactics_catalog.get('tactics'), dict) else {}
        presets = []
        if isinstance(tactics_map, dict):
            for tid in sorted([k for k in tactics_map.keys() if isinstance(k, str)]):
                cfg = tactics_map.get(tid)
                if not isinstance(cfg, dict):
                    continue
                tags = cfg.get('tags')
                tag_list = [str(x) for x in tags] if isinstance(tags, list) else []
                presets.append({
                    'tactic_id': str(tid),
                    'tags': tag_list,
                    'tactic_effect_summary': _tactic_effect_summary_v1(tactics_catalog=tactics_catalog, tactic_id=str(tid)),
                })
        defaults = tactics_catalog.get('defaults') if isinstance(tactics_catalog.get('defaults'), dict) else {}
        default_att = str(defaults.get('attacker') or 'AGGRESSIVE_PUSH')
        default_def = str(defaults.get('defender') or 'FORTIFY_DELAY')
        out['tactics_presets'] = presets
        out['default_tactics'] = {'attacker': default_att, 'defender': default_def}
        out['default_tactic'] = str(default_att)
        # Preview effects for UI: deterministic list in the same order as presets.
        preview: list[dict] = []
        for it in presets:
            tid = str(it.get('tactic_id') or '').strip()
            if not tid:
                continue
            preview.append(
                {
                    'tactic_id': tid,
                    'effect_breakdown': _tactic_effect_breakdown_ui_v1(tactics_catalog=tactics_catalog, tactic_id=tid),
                }
            )
        out['tactic_preview_effects'] = preview
    except (OSError, ValueError, TypeError, KeyError):
        out['tactics_presets'] = []
        out['default_tactics'] = {'attacker': 'AGGRESSIVE_PUSH', 'defender': 'FORTIFY_DELAY'}
        out['default_tactic'] = 'AGGRESSIVE_PUSH'
        out['tactic_preview_effects'] = []
    if not isinstance(build_sec, dict):
        return out

    active = build_sec.get("active")
    if isinstance(active, dict) and bool(active.get("active")):
        # Waiting is a valid next action, but has no CTA.
        hint = str(active.get("human_hint") or "").strip()
        ft = active.get("finish_tick")
        if not hint:
            hint = f"Build is in progress. Finishes at tick {ft}." if isinstance(ft, int) else "Build is in progress."
        out["title"] = "Wait"
        out["human_hint"] = hint
        out["can_start"] = False
        out["cta"] = None
        return out

    opts = build_sec.get("options")
    if not isinstance(opts, list):
        return out

    # First startable build option (deterministic: list is built in deterministic order).
    for o in opts:
        if not isinstance(o, dict):
            continue
        if not bool(o.get("can_start")):
            continue
        cta = o.get("cta")
        if not isinstance(cta, dict):
            # Fail-closed.
            return out
        cmd_type = str(cta.get("command_type") or "").strip()
        pb64 = str(cta.get("payload_b64") or "").strip()
        if not cmd_type or not pb64:
            return out
        key = str(o.get("key") or "").strip() or "building"
        out["title"] = f"Build: {key}"
        out["human_hint"] = f"Start building {key}."
        out["can_start"] = True
        out["cta"] = {"command_type": cmd_type, "payload_b64": pb64}
        return out

    # No startable option: surface first human_hint from blocked option, if present.
    for o in opts:
        if not isinstance(o, dict):
            continue
        hint = str(o.get("human_hint") or "").strip()
        if hint:
            out["title"] = "Next action"
            out["human_hint"] = hint
            out["can_start"] = False
            out["cta"] = None
            return out

    return out


def build_village_panel_v2(
    *,
    repo_root: Path,
    work_root: Path,
    tick: int,
    player_id: str,
    village_id: str,
    village: Dict[str, Any],
    village_state_hint: Dict[str, Any],
    village_upgrade_options: Dict[str, Any] | None,
    legacy_build_enabled: bool,
) -> Dict[str, Any]:
    """Build village_panel_v2 (v1 + suggested_action)."""
    v1 = build_village_panel_v1(
        repo_root=repo_root,
        tick=int(tick),
        village_id=str(village_id),
        village=village,
        village_state_hint=village_state_hint,
        village_upgrade_options=village_upgrade_options,
        legacy_build_enabled=bool(legacy_build_enabled),
    )
    try:
        suggested = pick_suggested_action_v1(panel=v1)
    except VillagePanelSuggestedActionError as e:
        raise VillagePanelContractError("village_panel_suggested_invalid") from e

    try:
        next_action = build_village_panel_section_next_action_v1(panel=v1)
    except VillagePanelNextActionError as e:
        raise VillagePanelContractError("village_panel_next_action_invalid") from e

    # Recent reports: pure projection over work_root/reports (SSOT-backed evidence).
    try:
        recent_reports = build_village_panel_section_recent_reports_v1(
            work_root=work_root,
            player_id=str(player_id),
            village_id=str(village_id),
            max_items=3,
        )
    except VillagePanelRecentReportsError as e:
        raise VillagePanelContractError("village_panel_recent_reports_invalid") from e

    # Market (hero market): projection-only list of top offers + buy CTAs (fail-closed).
    try:
        market = build_village_panel_section_market_v1(
            work_root=work_root,
            player_id=str(player_id),
            max_items=3,
        )
    except VillagePanelMarketError as e:
        raise VillagePanelContractError("village_panel_market_invalid") from e

    # Keep village_panel_v1 contract stable: include market section only when it has items.
    if isinstance(market, dict):
        its = market.get("items")
        if not (isinstance(its, list) and len(its) > 0):
            market = {"_skip": True}  # sentinel

    # PvP: deterministic top targets (fail-closed, only for owned villages).
    # Default OFF to keep village_panel_v1 contract stable. Enable with AURION_UI_VILLAGE_PANEL_PVP=1.
    pvp: Dict[str, Any] | None = None
    try:
        if os.getenv("AURION_UI_VILLAGE_PANEL_PVP", "0") == "1" and str(village.get("owner_id") or "") == str(player_id):
            pvp = build_village_panel_section_pvp_v1(work_root=work_root, player_id=str(player_id), village_id=str(village_id))
    except VillagePanelPvpError:
        pvp = None


    # Region dominance: projection-only score surface (fail-closed, only for owned villages).
    # Default OFF to keep village_panel_v1 contract stable. Enable with AURION_UI_VILLAGE_PANEL_REGION=1.
    region: Dict[str, Any] | None = None
    try:
        if os.getenv("AURION_UI_VILLAGE_PANEL_REGION", "0") == "1" and str(village.get("owner_id") or "") == str(player_id):
            region = build_village_panel_section_region_v1(work_root=work_root, village=village)
    except VillagePanelRegionError:
        region = None

    # World goal: projection-only scoreboard surface (fail-closed, only for owned villages).
    # Default OFF to keep village_panel_v1 contract stable. Enable with AURION_UI_WORLD_GOAL=1.
    world_goal: Dict[str, Any] | None = None
    try:
        if os.getenv("AURION_UI_WORLD_GOAL", "0") == "1" and str(village.get("owner_id") or "") == str(player_id):
            world_goal = build_village_panel_section_world_goal_v1(work_root=work_root, player_id=str(player_id))
    except VillagePanelWorldGoalError:
        world_goal = None

    # If we have a concrete last report result, surface a stable link in next_action.
    # This is projection-only (no side effects) and fail-closed.
    if isinstance(recent_reports, dict):
        items = recent_reports.get("items")
        if isinstance(items, list) and items:
            it0 = items[0]
            if isinstance(it0, dict):
                rid = str(it0.get("report_id") or "").strip()
                src = str(it0.get("source") or "report").strip() or "report"
                if rid and src == "report":
                    replay_id = str(it0.get("replay_id") or "").strip()
                    next_action["last_result"] = {
                        "report_id": rid,
                        "title": str(it0.get("title") or "").strip() or "Last result",
                        "url": "/api/game/reports/" + rid,
                        "replay_id": replay_id,
                        "replay_url": ("/api/game/replay/" + replay_id) if replay_id else "",
                    }
    out = dict(v1)
    out["schema"] = "village_panel_v2"
    out["suggested_action"] = suggested
    # Insert as the first section for player-facing UX; keep the rest order stable.
    secs = out.get("sections")
    if isinstance(secs, list):
        tail: list[Dict[str, Any]] = []
        if isinstance(world_goal, dict):
            tail.append(world_goal)
        if isinstance(region, dict):
            tail.append(region)
        if isinstance(pvp, dict):
            tail.append(pvp)
        if isinstance(market, dict) and not market.get("_skip"):
            tail.append(market)
        out["sections"] = [next_action, recent_reports] + [s for s in secs if isinstance(s, dict)] + tail
    return out


class VillagePanelRecentReportsError(Exception):
    pass


class VillagePanelMarketError(Exception):
    pass


class VillagePanelRegionError(Exception):
    pass


class VillagePanelWorldGoalError(Exception):
    pass


def build_tile_world_goal_hint_v1(
    *,
    work_root: Path,
    player_id: str | None = None,
) -> Dict[str, Any]:
    """Build a world-goal hint for tile_explain.

    Source of truth:
      - Projection-only from work_root/reports/region_control_v1.json.

    Contract:
      - Deterministic.
      - Fail-closed: missing report returns a minimal hint.
      - No side effects.
    """
    if not isinstance(work_root, Path):
        raise VillagePanelWorldGoalError("work_root_invalid")

    # Compute from TRUTH (projection-only). This keeps the map hint usable even when
    # the ops report has not been generated yet.
    from game.mvp.region_control_v1 import compute_region_control

    rep: Dict[str, Any]
    try:
        rep = compute_region_control(str(work_root), region_size=10)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        rep = {}

    overall_tag = ""
    ow = rep.get("overall_winner") if isinstance(rep, dict) else None
    if isinstance(ow, dict):
        overall_tag = str(ow.get("tag") or "").strip()

    dom = rep.get("dominance") if isinstance(rep, dict) else None
    items: list[Dict[str, Any]] = []
    if isinstance(dom, dict):
        for tag, n in sorted(dom.items()):
            t = str(tag or "").strip()
            if not t:
                continue
            try:
                regions = int(n or 0)
            except (OSError, ValueError, TypeError):
                continue
            items.append({"tag": t, "regions": int(regions)})

    items.sort(key=lambda x: (-int(x.get("regions") or 0), str(x.get("tag") or "")))

    # Optional: compute player alliance rank (projection only).
    your_tag = ""
    your_regions = 0
    your_rank = 0
    pid = str(player_id or "").strip()
    if pid:
        try:
            alliances_p = work_root / "alliances.json"
            if alliances_p.exists():
                alliances_obj = json.loads(alliances_p.read_text(encoding="utf-8"))
                member_of = alliances_obj.get("member_of") if isinstance(alliances_obj, dict) else None
                if isinstance(member_of, dict):
                    t = member_of.get(pid)
                    if isinstance(t, str) and t.strip():
                        your_tag = str(t).strip()
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            your_tag = ""

    if your_tag:
        # Compute rank from the same sorted list used for top_dominance.
        for i, it in enumerate(items, start=1):
            if str(it.get("tag") or "").strip() == your_tag:
                your_rank = int(i)
                try:
                    your_regions = int(it.get("regions") or 0)
                except (OSError, ValueError, TypeError):
                    your_regions = 0
                break

    return {
        "schema": "tile_world_goal_hint_v1",
        "goal": "Control regions",
        "overall_winner": str(overall_tag),
        "top_dominance": items[:3],
        "your_tag": str(your_tag),
        "your_rank": int(your_rank),
        "your_regions": int(your_regions),
        "human_hint": "World goal: control regions. Alliances compete for regional dominance across the map.",
    }



def build_village_panel_section_region_v1(
    *,
    work_root: Path,
    village: Dict[str, Any],
) -> Dict[str, Any]:
    """Build a region dominance section for the village panel.

    Contract:
      - Projection only (no side-effects).
      - Deterministic sorting: score desc, then region_id asc.
      - Fail-closed: unreadable villages.json returns empty top list and score 0.
    """
    if not isinstance(work_root, Path):
        raise VillagePanelRegionError("work_root_invalid")
    if not isinstance(village, dict):
        raise VillagePanelRegionError("village_invalid")

    try:
        from game.mvp.region_control import compute_region_scores, region_id_for
    except ImportError as e:
        raise VillagePanelRegionError(f"import_failed:{e}") from e

    try:
        x = int(village.get("x") or 0)
        y = int(village.get("y") or 0)
    except (OSError, ValueError, TypeError):
        x = 0
        y = 0

    size = 10
    rid = region_id_for(int(x), int(y), size=size)

    vpath = work_root / "villages.json"
    if not vpath.exists():
        scores = {}
    else:
        try:
            vdoc = json.loads(vpath.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
            vdoc = {}
        scores = compute_region_scores(vdoc, size=size)

    try:
        your_score = int(scores.get(rid) or 0)
    except (OSError, ValueError, TypeError):
        your_score = 0

    items = [{"region_id": str(rk), "score": int(rv)} for rk, rv in scores.items()]
    items.sort(key=lambda it: (-int(it.get("score") or 0), str(it.get("region_id") or "")))

    top = items[:5]

    hint = "Region score is the total resources + troop value in this region. Higher score indicates stronger presence."
    return {
        "kind": "region",
        "schema": "village_panel_region_v1",
        "region_id": str(rid),
        "your_score": int(your_score),
        "top_regions": top,
        "human_hint": str(hint),
    }


def build_village_panel_section_world_goal_v1(
    *,
    work_root: Path,
    player_id: str,
) -> Dict[str, Any]:
    """Build a world goal section for the village panel.

    Source of truth:
      - Projection-only from work_root/reports/region_control_v1.json.

    Contract:
      - Deterministic.
      - Fail-closed: missing report returns a minimal section.
      - No side effects.
    """
    if not isinstance(work_root, Path):
        raise VillagePanelWorldGoalError("work_root_invalid")

    rpath = work_root / "reports" / "region_control_v1.json"
    if not rpath.exists():
        return {
            "kind": "world_goal",
            "schema": "village_panel_world_goal_v1",
            "goal": "Control regions",
            "overall_winner": "",
            "top_dominance": [],
            "human_hint": "World goal: control regions. Evidence report is not available yet.",
        }

    try:
        doc = json.loads(rpath.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise VillagePanelWorldGoalError(f"report_read_failed:{e}") from e

    if not isinstance(doc, dict):
        raise VillagePanelWorldGoalError("report_root_invalid")

    overall = str(doc.get("overall_winner") or "").strip()

    dom = doc.get("dominance")
    items: list[Dict[str, Any]] = []
    if isinstance(dom, list):
        for it in dom:
            if not isinstance(it, dict):
                continue
            tag = str(it.get("tag") or "").strip()
            if not tag:
                continue
            try:
                regions = int(it.get("regions") or 0)
            except (OSError, ValueError, TypeError):
                continue
            items.append({"tag": tag, "regions": int(regions)})

    # Deterministic ordering: regions desc, tag asc.
    items.sort(key=lambda x: (-int(x.get("regions") or 0), str(x.get("tag") or "")))
    top = items[:5]

    pid = str(player_id or "").strip()
    your_tag = ""
    your_regions = 0
    your_rank = 0
    if pid:
        try:
            alliances_p = work_root / "alliances.json"
            if alliances_p.exists():
                alliances_obj = json.loads(alliances_p.read_text(encoding="utf-8"))
                member_of = alliances_obj.get("member_of") if isinstance(alliances_obj, dict) else None
                if isinstance(member_of, dict):
                    t = member_of.get(pid)
                    if isinstance(t, str) and t.strip():
                        your_tag = str(t).strip()
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            your_tag = ""

    if your_tag:
        for i, it in enumerate(items, start=1):
            if str(it.get("tag") or "").strip() == your_tag:
                your_rank = int(i)
                try:
                    your_regions = int(it.get("regions") or 0)
                except (OSError, ValueError, TypeError):
                    your_regions = 0
                break

    hint = "World goal: control regions. Alliances compete for regional dominance across the map."
    return {
        "kind": "world_goal",
        "schema": "village_panel_world_goal_v1",
        "goal": "Control regions",
        "overall_winner": str(overall),
        "top_dominance": top,
        "your_tag": str(your_tag),
        "your_rank": int(your_rank),
        "your_regions": int(your_regions),
        "human_hint": str(hint),
    }


def build_village_panel_section_market_v1(
    *,
    work_root: Path,
    player_id: str,
    max_items: int,
) -> Dict[str, Any]:
    """Build a hero market section for the village panel.

    Contract:
      - Projection only (no side-effects).
      - Deterministic sorting: price asc, then offer_id asc.
      - Fail-closed: if offers/balances are unreadable, return empty list.
    """
    if not isinstance(work_root, Path):
        raise VillagePanelMarketError("work_root_invalid")

    pid = str(player_id or "").strip()
    if not pid:
        raise VillagePanelMarketError("player_id_empty")

    n = int(max_items)
    if n <= 0 or n > 20:
        raise VillagePanelMarketError("max_items_invalid")

    # Read player GOLD balance (fail-closed to 0).
    try:
        from game.mvp.wallet import compute_wallet_balances
        balances = compute_wallet_balances(str(work_root))
        have_gold = int((balances.get(pid) or {}).get("GOLD") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
        have_gold = 0

    # Read hero market offers (fail-closed to empty).
    mpath = work_root / "hero_market.json"
    if not mpath.exists():
        return {"kind": "market", "schema": "village_panel_market_v1", "items": []}

    try:
        mdoc = json.loads(mpath.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise VillagePanelMarketError(f"hero_market_read_failed:{e}") from e

    offers = mdoc.get("offers") if isinstance(mdoc, dict) else None
    offers = offers if isinstance(offers, list) else []

    parsed: list[dict] = []
    for off in offers:
        if not isinstance(off, dict):
            continue
        oid = str(off.get("offer_id") or "").strip()
        price = off.get("price") if isinstance(off.get("price"), dict) else {}
        if not oid:
            continue
        if str(price.get("currency") or "") != "GOLD":
            continue
        try:
            amt = int(price.get("amount") or 0)
        except (OSError, ValueError, TypeError):
            amt = 0
        if amt <= 0:
            continue
        parsed.append({
            "offer_id": oid,
            "price": {"currency": "GOLD", "amount": int(amt)},
        })

    parsed.sort(key=lambda r: (int((r.get("price") or {}).get("amount") or 0), str(r.get("offer_id") or "")))

    items: list[dict] = []
    for off in parsed[:n]:
        oid = str(off.get("offer_id") or "").strip()
        amt = int(((off.get("price") or {}).get("amount") or 0))
        can_buy = bool(have_gold >= amt)
        cta = None
        hint = ""
        if can_buy:
            cta = {
                "command_type": "HERO_MARKET_BUY",
                "payload_b64": _b64_json_canonical(payload={"offer_id": oid}),
            }
            hint = "Buy this offer."
        else:
            hint = f"Need {amt} GOLD (have {have_gold})."
        items.append({
            "offer_id": oid,
            "price": {"currency": "GOLD", "amount": int(amt)},
            "can_buy": bool(can_buy),
            "human_hint": str(hint),
            "cta": cta if isinstance(cta, dict) else None,
        })

    return {"kind": "market", "schema": "village_panel_market_v1", "items": items}


def build_village_panel_section_recent_reports_v1(
    *,
    work_root: Path,
    player_id: str,
    village_id: str,
    max_items: int,
) -> Dict[str, Any]:
    """Build a recent_reports section for the village panel.

    Contract:
      - Deterministic ordering.
      - No side-effects.
      - No leak: only include reports relevant to the owned village or the player.
      - Fail-closed: returns empty items if reports are unreadable.
    """
    if not isinstance(work_root, Path):
        raise VillagePanelRecentReportsError("work_root_invalid")

    pid = str(player_id or "").strip()
    if not pid:
        raise VillagePanelRecentReportsError("player_id_empty")

    vid = str(village_id or "").strip()
    if not vid:
        raise VillagePanelRecentReportsError("village_id_empty")

    n = int(max_items)
    if n <= 0 or n > 20:
        raise VillagePanelRecentReportsError("max_items_invalid")

    reports_dir = work_root / "reports"
    if not reports_dir.exists() or not reports_dir.is_dir():
        return {"kind": "recent_reports", "schema": "village_panel_recent_reports_v1", "items": []}

    # Deterministic file listing.
    files = sorted([p for p in reports_dir.iterdir() if p.is_file() and p.suffix == ".json"], key=lambda p: p.name)
    if not files:
        # reports/ exists but has no JSON reports; fall back to events.jsonl.
        candidates = _recent_items_from_events_jsonl(work_root=work_root, player_id=pid, village_id=vid)
        if not candidates:
            return {"kind": "recent_reports", "schema": "village_panel_recent_reports_v1", "items": []}
        items_top = candidates[:n]
        for i, it in enumerate(items_top):
            if isinstance(it, dict):
                it["is_last_result"] = bool(i == 0)
        return {"kind": "recent_reports", "schema": "village_panel_recent_reports_v1", "items": items_top}

    def _is_relevant(*, obj: dict, filename: str) -> bool:
        # Prefer explicit tags over filename heuristics.
        if str(obj.get("village_id") or "") == vid:
            return True
        payload = obj.get("payload")
        if isinstance(payload, dict) and str(payload.get("village_id") or "") == vid:
            return True
        # Player-scoped reports (travel/scan/expedition/dungeon) can be relevant.
        if str(obj.get("player_id") or "") == pid:
            return True
        if isinstance(payload, dict) and str(payload.get("player_id") or "") == pid:
            return True
        # Deterministic fallback for legacy naming.
        if filename.startswith(f"build_start_{vid}_") or filename.startswith(f"build_finished_{vid}_"):
            return True
        return False

    # Bounded scan: take the newest 200 files by deterministic name order.
    scan = files[-200:]
    candidates: list[dict] = []
    for pth in scan:
        obj = _read_json_file(pth)
        if not isinstance(obj, dict):
            continue
        if not _is_relevant(obj=obj, filename=pth.name):
            continue
        tick = obj.get("tick")
        if not isinstance(tick, int):
            tick = obj.get("execute_tick")
        tick_i = int(tick) if isinstance(tick, int) else 0
        schema = str(obj.get("schema") or "")
        title = schema or pth.stem
        hint = ""
        for k in ["human_hint", "summary", "title", "reason"]:
            v = obj.get(k)
            if isinstance(v, str) and v.strip():
                hint = v.strip()
                break
        if not hint:
            payload = obj.get("payload")
            if isinstance(payload, dict):
                vv = payload.get("human_hint")
                if isinstance(vv, str) and vv.strip():
                    hint = vv.strip()
        if not hint:
            hint = pth.stem

        # Optional replay pointer for battle/raid reports.
        # Fail-closed: if missing/unparseable, keep empty string.
        replay_id = ""
        rid0 = obj.get("replay_id")
        if isinstance(rid0, str) and rid0.strip():
            replay_id = rid0.strip()
        else:
            rr = obj.get("replay_ref")
            if isinstance(rr, dict):
                rp = rr.get("path")
                if isinstance(rp, str) and rp.startswith("replays/") and rp.endswith(".json"):
                    replay_id = rp[len("replays/") : -len(".json")]
        candidates.append({
            "report_id": pth.name,
            "tick": tick_i,
            "schema": schema,
            "title": title,
            "human_hint": hint,
            "replay_id": replay_id,
            "url": "/api/game/reports/" + pth.name,
            "replay_url": ("/api/game/replay/" + replay_id) if replay_id else "",
            "source": "report",
        })

    # If we have no report candidates, we still may be able to surface an event-backed trail.
    # This stays SSOT-only and deterministic (events.jsonl is part of workdir truth).
    if not candidates:
        candidates = _recent_items_from_events_jsonl(work_root=work_root, player_id=pid, village_id=vid)

    # If still empty, fail-closed.
    if not candidates:
        return {"kind": "recent_reports", "schema": "village_panel_recent_reports_v1", "items": []}

    # Supplement: if we have fewer than N items from reports, fill the remainder from events.
    if len(candidates) < n:
        ev_items = _recent_items_from_events_jsonl(work_root=work_root, player_id=pid, village_id=vid)
        existing_ids = {str(x.get("report_id") or "") for x in candidates if isinstance(x, dict)}
        for it in ev_items:
            rid = str(it.get("report_id") or "")
            if not rid or rid in existing_ids:
                continue
            candidates.append(it)
            existing_ids.add(rid)
            if len(candidates) >= (n * 3):
                # Keep bounded even before sorting.
                break

    # Deterministic ordering: prefer combat/raid reports, then tick desc, report_id asc.
    def _combat_prio(schema_s: str) -> int:
        ss = str(schema_s or "")
        return 1 if ss in ("battle_report_v1", "raid_report_v1") else 0

    items_sorted = sorted(
        candidates,
        key=lambda x: (-_combat_prio(str(x.get("schema") or "")), -int(x.get("tick", 0) or 0), str(x.get("report_id") or "")),
    )
    items_top = items_sorted[:n]
    for i, it in enumerate(items_top):
        if isinstance(it, dict):
            it["is_last_result"] = bool(i == 0)
            # Normalize UI-facing fields (fail-closed).
            rid = str(it.get("report_id") or "")
            if rid and isinstance(it.get("url"), str) is False:
                it["url"] = "/api/game/reports/" + rid
            if isinstance(it.get("source"), str) is False:
                it["source"] = "report"
            rpid = str(it.get("replay_id") or "").strip()
            if rpid and isinstance(it.get("replay_url"), str) is False:
                it["replay_url"] = "/api/game/replay/" + rpid
    return {"kind": "recent_reports", "schema": "village_panel_recent_reports_v1", "items": items_top}


def _recent_items_from_events_jsonl(*, work_root: Path, player_id: str, village_id: str) -> list[dict]:
    """Derive recent report-like items from events.jsonl.

    Determinism:
      - Reads a bounded tail of the file.
      - Sorting is explicit.
    No-leak:
      - Only includes events that reference the player or village.
    """
    p = work_root / "events.jsonl"
    if not p.exists() or not p.is_file():
        return []

    pid = str(player_id or "").strip()
    vid = str(village_id or "").strip()
    if not pid or not vid:
        return []

    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []

    # Bounded tail.
    tail = lines[-500:]
    allow_types = {
        "REGISTER",
        "PLAYER_REGISTERED",
        "VILLAGE_SPAWNED",
        "TRAVEL_STARTED",
        "TRAVEL_FINISHED",
        "PLAYER_TRAVEL_STARTED",
        "PLAYER_TRAVEL_FINISHED",
        "SCAN_STARTED",
        "SCAN_FINISHED",
        "PLAYER_SCAN_STARTED",
        "PLAYER_SCAN_FINISHED",
        "BUILD_STARTED",
        "BUILD_FINISHED",
        "VILLAGE_BUILD_STARTED",
        "VILLAGE_BUILD_FINISHED",
        "HERO_MARKET_LISTED",
        "HERO_MARKET_BOUGHT",
        "HERO_MARKET_CANCELLED",
        "COMMAND_REJECTED",
    }
    out: list[dict] = []
    for ln in tail:
        if not ln.strip():
            continue
        try:
            ev = json.loads(ln)
        except (json.JSONDecodeError, ValueError, TypeError):
            continue
        if not isinstance(ev, dict):
            continue
        typ = str(ev.get("type") or "")
        if typ and typ not in allow_types:
            continue
        payload = ev.get("payload")
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        # Relevance: player/village referenced.
        # Market events use buyer_id/seller_id (not player_id).
        p_ref = str(payload.get("player_id") or ev.get("player_id") or "")
        buyer_ref = str(payload.get("buyer_id") or "")
        seller_ref = str(payload.get("seller_id") or "")
        v_ref = str(payload.get("village_id") or "")
        if p_ref != pid and buyer_ref != pid and seller_ref != pid and v_ref != vid:
            continue
        tick = ev.get("execute_tick")
        if not isinstance(tick, int):
            tick = ev.get("tick")
        tick_i = int(tick) if isinstance(tick, int) else 0
        ev_id = str(ev.get("id") or "")
        if not ev_id:
            # Stable fallback based on position in tail.
            ev_id = f"line_{len(out)}"
        rid = f"event_{ev_id}"
        # Human-facing formatting.
        title = typ or "event"
        hint = ""
        if typ == "COMMAND_REJECTED":
            reason = str(payload.get("reason") or "").strip()
            detail = str(payload.get("detail") or "").strip()
            title = f"Rejected: {reason}" if reason else "Rejected"
            # Prefer explicit detail for UX.
            if detail:
                hint = detail
        if typ == "HERO_MARKET_BOUGHT":
            title = "Market: Bought"
            oid = str(payload.get("offer_id") or "").strip()
            pg = payload.get("price_gold")
            try:
                pg_i = int(pg) if pg is not None else 0
            except (ValueError, TypeError):
                pg_i = 0
            if oid and pg_i > 0:
                hint = f"Bought offer {oid} for {pg_i} GOLD."
            elif oid:
                hint = f"Bought offer {oid}."
        if typ == "HERO_MARKET_LISTED":
            title = "Market: Listed"
            oid = str(payload.get("offer_id") or "").strip()
            pg = payload.get("price_gold")
            try:
                pg_i = int(pg) if pg is not None else 0
            except (ValueError, TypeError):
                pg_i = 0
            if oid and pg_i > 0:
                hint = f"Listed offer {oid} for {pg_i} GOLD."
            elif oid:
                hint = f"Listed offer {oid}."
        if typ == "HERO_MARKET_CANCELLED":
            title = "Market: Cancelled"
            oid = str(payload.get("offer_id") or "").strip()
            if oid:
                hint = f"Cancelled offer {oid}."
        if not hint and isinstance(payload.get("human_hint"), str) and str(payload.get("human_hint") or "").strip():
            hint = str(payload.get("human_hint") or "").strip()
        if not hint:
            hint = f"Event {typ} at tick {tick_i}" if typ else f"Event at tick {tick_i}"
        out.append({
            "report_id": rid,
            "tick": tick_i,
            "title": title,
            "human_hint": hint,
            "source": "event",
        })

    # Deterministic ordering for the derived list as well.
    return sorted(out, key=lambda x: (-int(x.get("tick", 0) or 0), str(x.get("report_id") or "")))



def _read_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None




def build_replay_view_v1(*, replay: Dict[str, Any]) -> Dict[str, Any]:
    """Transform a raw battle_replay into a UI-friendly replay view (deterministic).

    Contract:
      - frames is a list (stable order)
      - summary includes winner, losses, loot, tactics
    """
    if not isinstance(replay, dict):
        return {'schema': 'replay_view_v1', 'exists': False, 'error': 'invalid_replay'}
    phases = replay.get('phases') if isinstance(replay.get('phases'), list) else []
    tick0 = int(replay.get('tick') or 0)

    def _highlights(events: Any) -> List[Dict[str, Any]]:
        # Deterministic, schema-agnostic highlights for UI.
        # We only surface small summary hints; full raw events remain available.
        out_h: List[Dict[str, Any]] = []
        if not isinstance(events, list):
            return out_h
        for ev in events:
            if not isinstance(ev, dict):
                continue
            et = str(ev.get('type') or '')
            if et in ('damage', 'heal'):
                out_h.append({
                    'kind': et,
                    'side': str(ev.get('side') or ''),
                    'amount': int(ev.get('amount') or 0),
                })
            if et in ('loss', 'casualty'):
                out_h.append({
                    'kind': 'loss',
                    'side': str(ev.get('side') or ''),
                    'unit': str(ev.get('unit') or ''),
                    'amount': int(ev.get('amount') or 0),
                })
        # Keep it small and stable.
        return out_h[:8]

    frames: List[Dict[str, Any]] = []
    for i, ph in enumerate(phases):
        if not isinstance(ph, dict):
            continue
        pid = str(ph.get('id') or '')
        evs = ph.get('events') if isinstance(ph.get('events'), list) else []
        fr = {
            'idx': int(i),
            # UI timestamp: monotonic tick timeline for the replay story.
            'tick': int(tick0) + int(i),
            'phase': pid,
            'events': evs,
            'highlights': _highlights(evs),
        }
        # Battlefield viewer truth: per-side unit counts + morale after this phase
        # (battle_v1 already records snapshot_after; expose it, do not re-derive).
        snap = ph.get('snapshot_after')
        if isinstance(snap, dict):
            fr['snapshot_after'] = {
                'attacker_units': dict(snap.get('attacker_units') or {}),
                'defender_units': dict(snap.get('defender_units') or {}),
                'attacker_morale': int(snap.get('attacker_morale') or 0),
                'defender_morale': int(snap.get('defender_morale') or 0),
            }
        frames.append(fr)
    outcome = replay.get('outcome') if isinstance(replay.get('outcome'), dict) else {}
    losses = outcome.get('losses') if isinstance(outcome.get('losses'), dict) else {}
    loot = outcome.get('loot') if isinstance(outcome.get('loot'), dict) else {}
    atk = replay.get('attacker') if isinstance(replay.get('attacker'), dict) else {}
    dfd = replay.get('defender') if isinstance(replay.get('defender'), dict) else {}
    summary = {
        'winner': str(outcome.get('winner') or ''),
        'reason': str(outcome.get('reason') or ''),
        'losses': losses,
        'loot': loot,
        'attacker_tactic_used': str(atk.get('tactic') or ''),
        'defender_tactic_used': str(dfd.get('tactic') or ''),
    }
    highlights: List[Dict[str, Any]] = []
    for fr in frames:
        hs = fr.get('highlights')
        if isinstance(hs, list):
            for h in hs:
                if isinstance(h, dict):
                    hh = dict(h)
                    hh['tick'] = int(fr.get('tick') or 0)
                    highlights.append(hh)
    return {
        'schema': 'replay_view_v1',
        'exists': True,
        'battle_id': str(replay.get('battle_id') or ''),
        'tick': int(tick0),
        'summary': summary,
        'winner': str(summary.get('winner') or ''),
        'losses': losses,
        'loot': loot,
        'frames': frames,
        'highlights': highlights[:24],
    }
def _load_game_export_endpoint_contract_v5(*, repo_root: Path) -> Dict[str, Any] | None:
    p = repo_root / "game" / "contracts" / "game_export_endpoint_contract_v5.json"
    obj = _read_json_file(p)
    if not isinstance(obj, dict):
        return None
    if str(obj.get("schema") or "") != "game_export_endpoint_contract_v5":
        return None
    if not isinstance(obj.get("allowed_stages"), list):
        return None
    return obj


def _game_export_cache_path(*, work_root: Path) -> Path:
    return work_root / ".aurion" / "status" / "game_export_cache.json"


def _read_game_export_cache_v1(*, work_root: Path) -> Dict[str, Any] | None:
    p = _game_export_cache_path(work_root=work_root)
    obj = _read_json_file(p)
    if not isinstance(obj, dict):
        return None
    if str(obj.get("schema") or "") != "game_export_cache_v1":
        return None
    return obj


def _write_game_export_cache_v1(
    *,
    work_root: Path,
    stage: str,
    bundle_sha256: str,
    artifact_index_sha256: str,
    world_snapshot_sha256: str,
    battle_replays_sha256: str,
    economy_ledger_sha256: str,
    map_tiles_sha256: str,
) -> None:
    p = _game_export_cache_path(work_root=work_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload: Dict[str, Any] = {
        "schema": "game_export_cache_v1",
        "schema_version": 1,
        "exports": {
            str(stage): {
                "bundle_sha256": str(bundle_sha256),
                "artifact_index_sha256": str(artifact_index_sha256),
                "world_snapshot_sha256": str(world_snapshot_sha256),
                "battle_replays_sha256": str(battle_replays_sha256),
                "economy_ledger_sha256": str(economy_ledger_sha256),
                "map_tiles_sha256": str(map_tiles_sha256),
                "created_by": "clients/game_api/service.py#game_export_endpoint_v4",
                "schema_version": 1,
            }
        },
    }
    p.write_text(canonical_dumps(payload), encoding="utf-8")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_game_export_response_v1(*, repo_root: Path, work_root: Path, stage: str) -> Dict[str, Any]:
    """Build Game Export endpoint response.

    This function is used both by the HTTP handler and by deterministic
    evidence tools/tests to avoid drift.

    Contract:
      - stage must be MVP_READY
      - bundle_path must be exports/game_mvp_v1.zip
      - schema must be game_export_response_v1
    """

    contract_v5 = _load_game_export_endpoint_contract_v5(repo_root=repo_root)
    if contract_v5 is None:
        return {"error": "game_export_contract_missing"}

    stage_s = str(stage or "").strip() or "MVP_READY"
    allowed_stages = contract_v5.get("allowed_stages")
    if not isinstance(allowed_stages, list):
        return {"error": "game_export_contract_invalid"}
    if stage_s not in [str(x) for x in allowed_stages]:
        return {"error": "game_export_stage_not_allowed"}

    bundle_rel = (Path("exports") / "game_mvp_v1.zip").as_posix()
    bundle_path = work_root / bundle_rel
    report_path = work_root / "reports" / "game_export_bundle.json"
    snapshot_report_path = work_root / "reports" / "game_world_snapshot.json"
    artifact_index_report_path = work_root / "reports" / "game_artifact_index.json"

    def _load_report() -> Dict[str, Any]:
        if not report_path.exists():
            return {}
        obj = _read_json_file(report_path)
        return obj if isinstance(obj, dict) else {}

    def _ensure_artifact_index_report() -> None:
        if artifact_index_report_path.exists():
            return
        from tools.game_artifact_index_export import export_game_artifact_index

        export_game_artifact_index(repo_root=repo_root, work_root=work_root, seed=1)

    def _ensure_snapshot_report() -> None:
        if snapshot_report_path.exists():
            return
        from tools.game_world_snapshot_export import export_game_world_snapshot

        export_game_world_snapshot(repo_root=repo_root, work_root=work_root, seed=1, ticks=5)

    # Immutability: if cache exists for stage, endpoint MUST return cached sha fields.
    cache_obj = _read_game_export_cache_v1(work_root=work_root)
    cache_exports = cache_obj.get("exports") if isinstance(cache_obj, dict) else None
    cached: Dict[str, Any] | None = None
    if isinstance(cache_exports, dict):
        c = cache_exports.get(stage_s)
        if isinstance(c, dict):
            cached = c

    if cached is None:
        # First-time export: produce artifacts deterministically, then cache stable shas.
        try:
            from tools.game_export_bundle_v1 import export_game_export_bundle_v1

            export_game_export_bundle_v1(repo_root=repo_root, work_root=work_root)
            _ensure_snapshot_report()
            _ensure_artifact_index_report()
        except (OSError, ValueError, TypeError, ImportError) as e:
            return {"error": f"game_export_failed:{e.__class__.__name__}"}

        rep = _load_report()
        bundle_sha256 = str(rep.get("bundle_sha256") or "")
        if not bundle_sha256 or not bundle_path.exists():
            return {"error": "game_export_report_missing_fields"}
        if _sha256_file(bundle_path) != bundle_sha256:
            return {"error": "game_export_bundle_state_invalid"}

        snapshot_sha256 = _sha256_file(snapshot_report_path) if snapshot_report_path.exists() else ""
        if not snapshot_sha256:
            return {"error": "game_world_snapshot_missing"}

        artifact_index_sha256 = _sha256_file(artifact_index_report_path) if artifact_index_report_path.exists() else ""
        if not artifact_index_sha256:
            return {"error": "game_artifact_index_missing"}

        artifacts_root = work_root / "game" / "out" / "artifacts"
        battle_replays_sha256 = _sha256_file(artifacts_root / "battle_replays.json") if artifacts_root.exists() else ""
        economy_ledger_sha256 = _sha256_file(artifacts_root / "economy_ledger.json") if artifacts_root.exists() else ""
        map_tiles_sha256 = _sha256_file(artifacts_root / "map_tiles.json") if artifacts_root.exists() else ""
        if not battle_replays_sha256 or not economy_ledger_sha256 or not map_tiles_sha256:
            missing: List[str] = []
            if not battle_replays_sha256:
                missing.append("artifacts/battle_replays.json")
            if not economy_ledger_sha256:
                missing.append("artifacts/economy_ledger.json")
            if not map_tiles_sha256:
                missing.append("artifacts/map_tiles.json")
            return {
                "error": {
                    "code": "contract_violation",
                    "reason": "payload_missing",
                    "details": sorted(missing),
                }
            }

        _write_game_export_cache_v1(
            work_root=work_root,
            stage=stage_s,
            bundle_sha256=bundle_sha256,
            artifact_index_sha256=artifact_index_sha256,
            world_snapshot_sha256=snapshot_sha256,
            battle_replays_sha256=battle_replays_sha256,
            economy_ledger_sha256=economy_ledger_sha256,
            map_tiles_sha256=map_tiles_sha256,
        )
        cached = {
            "bundle_sha256": bundle_sha256,
            "artifact_index_sha256": artifact_index_sha256,
            "world_snapshot_sha256": snapshot_sha256,
            "battle_replays_sha256": battle_replays_sha256,
            "economy_ledger_sha256": economy_ledger_sha256,
            "map_tiles_sha256": map_tiles_sha256,
        }

    # Cache exists: validate disk matches cached shas and do not regenerate.
    bundle_sha_cached = str(cached.get("bundle_sha256") or "")
    artifact_index_sha_cached = str(cached.get("artifact_index_sha256") or "")
    snapshot_sha_cached = str(cached.get("world_snapshot_sha256") or "")
    battle_replays_sha_cached = str(cached.get("battle_replays_sha256") or "")
    economy_ledger_sha_cached = str(cached.get("economy_ledger_sha256") or "")
    map_tiles_sha_cached = str(cached.get("map_tiles_sha256") or "")
    if (
        not bundle_sha_cached
        or not artifact_index_sha_cached
        or not snapshot_sha_cached
        or not battle_replays_sha_cached
        or not economy_ledger_sha_cached
        or not map_tiles_sha_cached
    ):
        return {"error": "game_export_cache_invalid"}

    errors: List[str] = []
    if not bundle_path.exists() or _sha256_file(bundle_path) != bundle_sha_cached:
        errors.append("bundle_sha256_mismatch")
    if not snapshot_report_path.exists() or _sha256_file(snapshot_report_path) != snapshot_sha_cached:
        errors.append("world_snapshot_sha256_mismatch")
    if not artifact_index_report_path.exists() or _sha256_file(artifact_index_report_path) != artifact_index_sha_cached:
        errors.append("artifact_index_sha256_mismatch")

    # Payload artifacts live under game/out/artifacts.
    artifacts_root = work_root / "game" / "out" / "artifacts"
    if not (artifacts_root / "battle_replays.json").exists():
        errors.append("payload_missing:artifacts/battle_replays.json")
    elif _sha256_file(artifacts_root / "battle_replays.json") != battle_replays_sha_cached:
        errors.append("payload_sha_mismatch:artifacts/battle_replays.json")
    if not (artifacts_root / "economy_ledger.json").exists():
        errors.append("payload_missing:artifacts/economy_ledger.json")
    elif _sha256_file(artifacts_root / "economy_ledger.json") != economy_ledger_sha_cached:
        errors.append("payload_sha_mismatch:artifacts/economy_ledger.json")
    if not (artifacts_root / "map_tiles.json").exists():
        errors.append("payload_missing:artifacts/map_tiles.json")
    elif _sha256_file(artifacts_root / "map_tiles.json") != map_tiles_sha_cached:
        errors.append("payload_sha_mismatch:artifacts/map_tiles.json")

    # Validate that the on-disk artifact index matches the payload bytes.
    out_root = work_root / "game" / "out"
    idx_path = out_root / "game_index.json"
    if not idx_path.exists():
        errors.append("artifact_index_file_missing:game/out/game_index.json")
    else:
        idx_obj = _read_json_file(idx_path)
        # NOTE: game_index.json uses the legacy key name "index" (list of entries).
        # Do not rename without bumping the contract + tests.
        entries = idx_obj.get("index") if isinstance(idx_obj, dict) else None
        entry_map: Dict[str, str] = {}
        if isinstance(entries, list):
            for e in entries:
                if isinstance(e, dict):
                    p = str(e.get("path") or "")
                    s = str(e.get("sha256") or "")
                    if p and s:
                        entry_map[p] = s
        for rel_p in [
            "artifacts/battle_replays.json",
            "artifacts/economy_ledger.json",
            "artifacts/map_tiles.json",
        ]:
            want = entry_map.get(rel_p)
            full = out_root / Path(rel_p)
            if want is None:
                errors.append(f"artifact_index_missing_entry:{rel_p}")
                continue
            if not full.exists():
                errors.append(f"payload_missing:{rel_p}")
                continue
            got = _sha256_file(full)
            if got != want:
                errors.append(f"artifact_index_mismatch:{rel_p}")

    if errors:
        return {
            "error": {
                "code": "contract_violation",
                "reason": "artifact_index_mismatch" if any(e.startswith("artifact_index_") for e in errors) else "payload_sha_mismatch",
                "details": sorted(errors),
            }
        }

    rep = _load_report()
    want_stage = str(rep.get("stage") or "")
    want_path = str(rep.get("bundle_path") or "")
    if want_stage != "MVP_READY" or want_path != bundle_rel:
        return {"error": "game_export_bundle_state_invalid"}

    if not isinstance(rep, dict):
        return {"error": "game_export_report_invalid"}
    bundle_sha256 = str(bundle_sha_cached)
    inputs_hash = str(rep.get("inputs_hash") or "")
    if not bundle_sha256 or not inputs_hash:
        return {"error": "game_export_report_missing_fields"}

    contract_path_repo = repo_root / "game" / "contracts" / "game_export_contract_v1.json"
    contract_rel = (Path("game") / "contracts" / "game_export_contract_v1.json").as_posix()
    contract_sha256 = _sha256_file(contract_path_repo) if contract_path_repo.exists() else ""
    report_sha256 = _sha256_file(report_path) if report_path.exists() else ""
    snapshot_sha256 = str(snapshot_sha_cached)
    artifact_index_sha256 = str(artifact_index_sha_cached)
    battle_replays_sha256 = str(battle_replays_sha_cached)
    economy_ledger_sha256 = str(economy_ledger_sha_cached)
    map_tiles_sha256 = str(map_tiles_sha_cached)

    endpoint_inputs_hash = hashlib.sha256(
        canonical_dumps(
            {
                "contract_sha256": contract_sha256,
                "export_report_sha256": report_sha256,
                "bundle_sha256": bundle_sha256,
                "world_snapshot_sha256": snapshot_sha256,
                "artifact_index_sha256": artifact_index_sha256,
                "battle_replays_sha256": battle_replays_sha256,
                "economy_ledger_sha256": economy_ledger_sha256,
                "map_tiles_sha256": map_tiles_sha256,
                "stage": "MVP_READY",
            }
        ).encode("utf-8")
    ).hexdigest()

    return {
        "schema": "game_export_response_v1",
        "schema_version": 1,
        "stage": "MVP_READY",
        "bundle_path": bundle_rel,
        "bundle_sha256": bundle_sha256,
        "world_snapshot_sha256": snapshot_sha256,
        "artifact_index_sha256": artifact_index_sha256,
        "battle_replays_sha256": battle_replays_sha256,
        "economy_ledger_sha256": economy_ledger_sha256,
        "map_tiles_sha256": map_tiles_sha256,
        "contract_path": contract_rel,
        "contract_sha256": contract_sha256,
        "inputs_hash": endpoint_inputs_hash,
        "generated_by": "clients/game_api/service.py#game_export_endpoint_v4",
    }


def _game_api_errors_log_path(workdir: str) -> Path:
    """Path for non-truth, best-effort API error logs.

    This log is *not* part of truth/proof; it exists to improve crash resilience and
    debugging when an unexpected exception would otherwise drop the connection.
    """
    wd = Path(workdir)
    return wd / ".aurion" / "logs" / "game_api_errors.jsonl"


def _append_game_api_error_jsonl(*, workdir: str, rec: Dict[str, Any]) -> None:
    path = _game_api_errors_log_path(workdir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        dump = canonical_dumps(rec)
        if isinstance(dump, (bytes, bytearray)):
            line = bytes(dump).decode("utf-8") + "\n"
        else:
            line = str(dump) + "\n"
        # Append-only. This is best-effort observability, not truth.
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    except (OSError, UnicodeDecodeError, ValueError):
        # Best-effort only: never crash the server because observability failed.
        return


def _start_test_server(workdir: str, web_root: str | None = None, host: str = "127.0.0.1") -> tuple[socketserver.TCPServer, int]:
    """Start the API server in-process for tests.

    This is a small internal helper used by tests (no external deps).
    """
    os.environ.setdefault("AURION_DISABLE_RATE_LIMIT", "1")
    root = Path(web_root).resolve() if web_root else None
    cfg = _ServerConfig(workdir=workdir, web_root=root)
    httpd, port = create_server(cfg, host=host, port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _balance_repo_default_path() -> Path:
    return _repo_root() / "game" / "config" / "mvp_balance.json"


def _balance_override_path(require_env: bool = True) -> Path:
    """Path to DEV balance override outside repo.

    Writes must never touch repo. Override lives in:
      AURION_DATA_DIR/config/mvp_balance.json
    """
    data_root = (os.environ.get("AURION_DATA_DIR") or "").strip()
    if not data_root:
        if require_env:
            raise RuntimeError("AURION_DATA_DIR must be set for dev balance writes (no repo writes).")
        # If env not set and we only need a path for reading, point to repo default.
        return _balance_repo_default_path()
    p = (Path(data_root).resolve() / "config" / "mvp_balance.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    # Hard guard: never allow repo writes.
    from aurion_core.repo_guard import assert_path_not_in_repo
    assert_path_not_in_repo(p)
    return p


def _balance_profiles_dir(require_env: bool = True) -> Path:
    data_root = (os.environ.get("AURION_DATA_DIR") or "").strip()
    if not data_root:
        if require_env:
            raise RuntimeError("AURION_DATA_DIR must be set for dev balance profile writes (no repo writes).")
        # legacy read-only repo fallback
        return _repo_root() / "game" / "config" / "dev_balance_profiles"
    d = (Path(data_root).resolve() / "config" / "dev_balance_profiles")
    d.mkdir(parents=True, exist_ok=True)
    from aurion_core.repo_guard import assert_path_not_in_repo
    assert_path_not_in_repo(d)
    return d


def _is_dev_mode() -> bool:
    v = str(os.environ.get("AURION_DEV_MODE", "")).strip()
    return v in ("1", "true", "TRUE", "yes", "YES", "on", "ON")


def _validate_balance_payload(data: dict) -> Tuple[bool, str]:
    """Best-effort validation for mvp_balance.json. Keeps the tool safe."""
    required = [
        "resource_rate_per_tick",
        "resource_cap",
        "travel_time_ticks",
        "loot_percent",
        "max_loot_percent",
        "newbie_shield_ticks",
        "attack_cooldown_ticks",
        "tick_interval_seconds",
    ]
    for k in required:
        if k not in data:
            return False, f"missing key: {k}"
    try:
        rr = float(data["resource_rate_per_tick"])
        rc = float(data["resource_cap"])
        tt = int(data["travel_time_ticks"])
        lp = float(data["loot_percent"])
        mlp = float(data["max_loot_percent"])
        ns = int(data["newbie_shield_ticks"])
        cd = int(data["attack_cooldown_ticks"])
        ti = float(data["tick_interval_seconds"])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        # Don't "swallow" this silently: return a typed error and emit an ops signal.
        # (No wall-clock fields; this stays deterministic with respect to tick inputs.)
        ops_warn("balance_payload_type_error", f"{e.__class__.__name__}: {e}")
        return False, f"type error: {e.__class__.__name__}: {e}"
    if rr < 0 or rc < 0:
        return False, "resource_rate_per_tick/resource_cap must be >= 0"
    if tt < 0:
        return False, "travel_time_ticks must be >= 0"
    if not (0.0 <= lp <= 1.0):
        return False, "loot_percent must be in [0,1]"
    if not (0.0 <= mlp <= 1.0):
        return False, "max_loot_percent must be in [0,1]"
    if mlp < lp:
        return False, "max_loot_percent must be >= loot_percent"
    if ns < 0 or cd < 0:
        return False, "newbie_shield_ticks/attack_cooldown_ticks must be >= 0"
    if ti <= 0:
        return False, "tick_interval_seconds must be > 0"
    return True, "ok"
from game.client_writer import WriterError, write_command, ensure_player_and_village
from game.mvp.governance_read import format_proposal_summary, list_active_proposals
from game.mvp.dao_engine_v1 import list_proposals as dao_list_proposals, propose as dao_propose, vote as dao_vote, tally_votes as dao_tally_votes
from game.mvp.reports_cli import list_reports_for_player, read_report
from game.mvp.status_cli import read_status_summary
from game.mvp.keys_audit_v1 import tail_key_audit
from game.mvp.activity import append_event as append_activity_event
from game.mvp.squads_cli import list_squads, upsert_squad, delete_squad
from game.alpha.heroes import get_hero
from game.alpha.research import get_research_state, load_tech, compute_research_effects
from game.mvp.tick_runner import _build_costs
from game.mvp.economy_costs import build_duration_ticks
from game.mvp.rulesets import get_ruleset
from game.mvp.economy_costs import build_cost as _build_cost_static
from game.mvp.ledger import project_balance as _project_wallet_balance

from clients.game_api.telegram_auth import verify_init_data

from game.world.map_generator import get_tile


_PROTECTED_ENDPOINTS = load_protected_endpoints(Path(__file__).resolve().parents[2])
_RATE_LIMITER = RateLimiter()


def _data_dir() -> Path | None:
    v = str(os.environ.get("AURION_DATA_DIR") or "").strip()
    if not v:
        return None
    return Path(v).resolve()


def _sessions_registry_path() -> Path:
    d = _data_dir()
    if d is None:
        # If no global data dir, prefer per-workdir registry when workdir context is set.
        wd_s = str(_RATE_LIMIT_WORKDIR.get() or "").strip()
        if wd_s:
            wd = Path(wd_s)
            p = wd / ".aurion" / "sessions.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            return p
        # Fallback: single shared registry (legacy behavior).
        return (_repo_root() / ".__no_data_dir__" / "sessions.json")
    p = d / "sessions.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        from aurion_core.repo_guard import assert_path_not_in_repo
        assert_path_not_in_repo(p)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        ops_warn("repo_guard_check_failed", str(e))
        # best-effort; tests can run without repo_guard
        pass
    return p


def _load_sessions_registry() -> dict:
    p = _sessions_registry_path()
    if not p.exists():
        return {"schema": "sessions_v0", "items": []}
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return {"schema": "sessions_v0", "items": []}
    if not isinstance(obj, dict):
        return {"schema": "sessions_v0", "items": []}
    if "items" not in obj or not isinstance(obj.get("items"), list):
        obj["items"] = []
    if "rate_limit" not in obj or not isinstance(obj.get("rate_limit"), dict):
        obj["rate_limit"] = {}
    obj.setdefault("schema", "sessions_v0")
    return obj


def _save_sessions_registry(obj: dict) -> None:
    p = _sessions_registry_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(_canonical_json(obj), encoding="utf-8")
    tmp.replace(p)


def _rate_limit_key_from_session() -> Optional[str]:
    tok = str(_RATE_LIMIT_SESSION_TOKEN.get() or "").strip()
    if not tok:
        return None
    h = hashlib.sha256(tok.encode("utf-8")).hexdigest()[:16]
    return f"sess:{h}"


def _rate_limit_registry_update(key: str, *, limit: int, window_ticks: int) -> Optional[str]:
    # If no data dir, skip registry-based limit.
    if _data_dir() is None:
        return None
    reg = _load_sessions_registry()
    rl = reg.get("rate_limit") if isinstance(reg.get("rate_limit"), dict) else {}
    cur = int(_RATE_LIMIT_TICK.get() or 0)
    entry = rl.get(key) if isinstance(rl.get(key), dict) else {}
    last_tick = int(entry.get("last_tick") or 0)
    window_start = int(entry.get("window_start_tick") or cur)
    window_count = int(entry.get("window_count") or 0)
    count_in_tick = int(entry.get("count_in_tick") or 0)

    if last_tick != cur:
        count_in_tick = 0
    if cur - window_start >= int(window_ticks):
        window_start = cur
        window_count = 0

    if count_in_tick >= int(limit):
        return "rate_limited"

    count_in_tick += 1
    window_count += 1
    rl[key] = {
        "last_tick": int(cur),
        "count_in_tick": int(count_in_tick),
        "window_start_tick": int(window_start),
        "window_count": int(window_count),
    }
    reg["rate_limit"] = rl
    _save_sessions_registry(reg)
    return None


def resolve_workdir_for_session(default_workdir: str, session_id: str | None) -> str:
    """Resolve workdir based on dev session_id.

    - If session_id is not provided or registry isn't available -> default_workdir.
    - Registry file lives at AURION_DATA_DIR/sessions.json.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return str(default_workdir)
    # If no data dir, keep single-session behavior.
    if _data_dir() is None:
        return str(default_workdir)
    reg = _load_sessions_registry()
    items = reg.get("items")
    if not isinstance(items, list):
        return str(default_workdir)
    for it in items:
        if isinstance(it, dict) and str(it.get("session_id") or "") == sid:
            wd = str(it.get("workdir") or "").strip()
            if wd:
                return wd
    return str(default_workdir)




def player_id_from_telegram_user(user_id: int) -> str:
    return f"tg_{int(user_id)}"


def _write_truth_json_atomic(workdir: str, file_name: str, obj: dict) -> None:
    p = Path(workdir) / file_name
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = ensure_schema_version(file_name, obj)
    validate_doc(file_name, doc)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(canonical_dumps(doc), encoding="utf-8")
    tmp.replace(p)


# In-memory (process-local) rate limiter. API layer only.
# Keyed by player_id (and some composite keys), values are request ticks.
#
# IMPORTANT: This must not leak across tests/workdirs. ContextVars provide request-local
# isolation (and thread safety for the http server).
_RATE: Dict[str, list[int]] = {}

# beta/start can be triggered multiple times in quick succession (double-click,
# multi-tab, portal+UI probing). To keep UX snappy and avoid accidental 429s,
# we make beta/start idempotent for a short window by returning the last
# successful response for the same remote.
_BETA_START_LAST: Dict[str, Tuple[float, Dict[str, Any]]] = {}

_RATE_LIMIT_TICK: ContextVar[int] = ContextVar("aurion_rate_limit_tick", default=0)
_RATE_LIMIT_TICK_INTERVAL_SECONDS: ContextVar[float] = ContextVar("aurion_rate_limit_tick_interval_seconds", default=1.0)
_RATE_LIMIT_SESSION_TOKEN: ContextVar[str] = ContextVar("aurion_rate_limit_session_token", default="")
_RATE_LIMIT_WORKDIR: ContextVar[str] = ContextVar("aurion_rate_limit_workdir", default="")


def _set_rate_limit_context(current_tick: int, tick_interval_seconds: float, session_token: str, workdir: str) -> None:
    _RATE_LIMIT_TICK.set(int(current_tick))
    _RATE_LIMIT_TICK_INTERVAL_SECONDS.set(float(tick_interval_seconds or 1.0))
    _RATE_LIMIT_SESSION_TOKEN.set(str(session_token or ""))
    _RATE_LIMIT_WORKDIR.set(str(workdir or ""))

# In-memory (process-local) sequence for happy-path runs.
_HP_SEQ: int = 0


def _rate_limit(player_id: str, *, limit_per_sec: int = 5) -> Optional[str]:
    """Return error code if rate-limited, else None.

    NOTE: rate limits are tick-based (no wall-clock) in open beta.
    """
    if str(os.environ.get("AURION_DISABLE_RATE_LIMIT") or "").strip().lower() in (
        "1", "true", "yes", "on",
    ):
        return None
    cur = int(_RATE_LIMIT_TICK.get() or 0)
    skey = _rate_limit_key_from_session()
    if skey:
        reg_err = _rate_limit_registry_update(skey, limit=int(limit_per_sec), window_ticks=1)
        if reg_err:
            return reg_err
    wd_s = str(_RATE_LIMIT_WORKDIR.get() or "").strip()
    if wd_s:
        key = "wd:" + hashlib.sha256(wd_s.encode("utf-8")).hexdigest()[:16] + ":player:" + str(player_id)
    else:
        key = str(player_id)
    buf = _RATE.get(key)
    if buf is None:
        buf = []
        _RATE[key] = buf
    buf = [t for t in buf if int(t) == cur]
    if len(buf) >= int(limit_per_sec):
        _RATE[key] = buf
        return "rate_limited"
    buf.append(cur)
    _RATE[key] = buf
    return None


def _rate_limit_tick(world_tick: int, tick_interval_seconds: float) -> int:
    """Return a monotonically increasing tick for API rate limiting.

    We cannot rely on the game/world tick here because early bootstrap calls
    (like /api/game/beta/start) happen before the ticker starts and the world
    tick may remain 0 for a while, which would make the per-tick limiter never reset.
    This tick is used ONLY for API throttling (ops layer), not for truth/state.
    """
    try:
        interval = float(tick_interval_seconds) if tick_interval_seconds else 1.0
    except (TypeError, ValueError):
        interval = 1.0
    if interval <= 0:
        interval = 1.0
    wall_tick = int(time.monotonic() / interval)
    try:
        wt = int(world_tick)
    except (TypeError, ValueError):
        wt = 0
    return wt if wt > wall_tick else wall_tick


def _rate_limit_window(key: str, *, limit: int, window_seconds: int) -> Optional[str]:
    """Simple tick-based sliding-window limiter (anti-abuse; not game logic)."""
    if str(os.environ.get("AURION_DISABLE_RATE_LIMIT") or "").strip().lower() in (
        "1", "true", "yes", "on",
    ):
        return None
    cur = int(_RATE_LIMIT_TICK.get() or 0)
    skey = _rate_limit_key_from_session()
    interval = float(_RATE_LIMIT_TICK_INTERVAL_SECONDS.get() or 1.0)
    window_ticks = max(1, int(round(float(window_seconds) / max(1e-6, interval))))
    if skey:
        reg_err = _rate_limit_registry_update(f"{skey}:{key}", limit=int(limit), window_ticks=int(window_ticks))
        if reg_err:
            return reg_err
    buf = _RATE.get(key)
    if buf is None:
        buf = []
        _RATE[key] = buf
    cutoff = cur - window_ticks
    buf = [t for t in buf if int(t) > cutoff]
    if len(buf) >= int(limit):
        _RATE[key] = buf
        return "rate_limited"
    buf.append(cur)
    _RATE[key] = buf
    return None

def _load_onboarding_flow() -> dict:
    """Load server-side onboarding flow (data-driven)."""
    # Path: repo_root/game/mvp/flows/onboarding_v1.json
    try:
        here = Path(__file__).resolve()
        repo_root = here.parents[2]
        flow_p = repo_root / "game" / "mvp" / "flows" / "onboarding_v1.json"
        if flow_p.exists():
            return json.loads(flow_p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        ops_warn("onboarding_flow_load_failed", str(e))
        pass
    return {
        "flow_id": "onboarding_v1",
        "version": 1,
        "steps": [
            {"id": "welcome"},
            {"id": "open_map"},
            {"id": "build_farm"},
            {"id": "train_units"},
            {"id": "attack_npc"},
            {"id": "view_report_replay"},
            {"id": "claim_identity"},
        ],
    }


def _beta_alloc_guest_id(workdir: str) -> str:
    wd = Path(workdir)
    meta_p = wd / "world_meta.json"
    meta = {}
    try:
        if meta_p.exists():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        meta = {}
    if not isinstance(meta, dict):
        meta = {}

    # Ensure schema compliance for truth writer.
    # world_meta.json is validated by schema_registry (world_meta requires:
    # schema, schema_version, world_seed).
    if meta.get("schema") != "world_meta":
        meta["schema"] = "world_meta"
    try:
        meta["schema_version"] = int(meta.get("schema_version", 1) or 1)
    except (TypeError, ValueError):
        meta["schema_version"] = 1
    try:
        meta["world_seed"] = int(meta.get("world_seed", 1) or 1)
    except (TypeError, ValueError):
        meta["world_seed"] = 1
    seq = int(meta.get("next_guest_seq", 1) or 1)
    meta["next_guest_seq"] = int(seq) + 1
    _write_truth_json_atomic(workdir, "world_meta.json", meta)
    return f"guest_{seq:05d}"


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "").strip())

def _is_player_admin_locked(workdir: str, player_id: str) -> bool:
    try:
        wd = Path(workdir)
        p = wd / "players.json"
        if not p.exists():
            return False
        doc = json.loads(p.read_text(encoding="utf-8"))
        pm = doc.get("players") if isinstance(doc, dict) else None
        rec = pm.get(str(player_id)) if isinstance(pm, dict) else None
        return bool((rec or {}).get("admin_locked")) if isinstance(rec, dict) else False
    except (OSError, UnicodeDecodeError, ValueError):
        return False




def _beta_spiral_positions(limit: int = 10000) -> list[tuple[int,int]]:
    """Deterministic spiral around (0,0)."""
    out: list[tuple[int,int]] = []
    x = y = 0
    dx, dy = 0, -1
    for _ in range(limit):
        out.append((x, y))
        # turn when needed (classic spiral)
        if (x == y) or (x < 0 and x == -y) or (x > 0 and x == 1 - y):
            dx, dy = -dy, dx
        x += dx
        y += dy
    return out

def _beta_next_spawn(workdir: str, *, count: int = 1, commit: bool = True) -> list[tuple[int,int]]:
    """Pick next free spawn tiles deterministically (no RNG/time).

    If commit=False, the cursor in world_meta.json is NOT advanced (peek only).
    """
    wd = Path(workdir)
    meta_p = wd / "world_meta.json"
    meta: dict = {}
    try:
        if meta_p.exists():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    # read occupied map tiles from villages.json (tolerant; MVP)
    occ: set[str] = set()
    try:
        vj = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
        vmap = vj.get("villages") if isinstance(vj, dict) else {}
        if isinstance(vmap, dict):
            for _, vv in vmap.items():
                if not isinstance(vv, dict):
                    continue
                loc = vv.get("location") if isinstance(vv.get("location"), dict) else vv
                try:
                    rawx = loc.get("x")
                    rawy = loc.get("y")
                    if rawx is None or rawy is None:
                        continue
                    ox = int(rawx)
                    oy = int(rawy)
                    occ.add(f"{ox},{oy}")
                except (TypeError, ValueError) as e:
                    ops_warn("spawn_meta_parse_failed", str(e))
                    pass
    except (OSError, UnicodeDecodeError, ValueError) as e:
        ops_warn("spawn_meta_load_failed", str(e))
        pass

    poi_context = None
    try:
        world_doc = json.loads((wd / "world.json").read_text(encoding="utf-8"))
        if isinstance(world_doc, dict):
            from game.world.map_poi_resolver_v1 import PoiResolverContext

            poi_context = PoiResolverContext.from_world(world_doc)
    except (OSError, UnicodeDecodeError, ValueError, TypeError, ImportError):
        poi_context = None

    seq = int(meta.get("next_spawn_seq", 0) or 0)
    spiral = _beta_spiral_positions(20000)
    picks: list[tuple[int,int]] = []
    i = int(seq)
    while len(picks) < int(count) and i < len(spiral):
        x, y = spiral[i]
        key = f"{x},{y}"
        has_poi = bool(poi_context and poi_context.resolve_at(int(x), int(y)))
        if key not in occ and not has_poi:
            picks.append((x, y))
        i += 1

    meta_next = int(i)
    if commit:
        meta["next_spawn_seq"] = meta_next
        _write_truth_json_atomic(workdir, "world_meta.json", meta)
    return picks


def _beta_peek_spawn(workdir: str, *, count: int = 3) -> list[tuple[int,int]]:
    """Peek spawn options deterministically without advancing the cursor."""
    return _beta_next_spawn(workdir, count=int(count), commit=False)


def _is_valid_claim_name(name: str) -> Optional[str]:
    if not name:
        return "missing_name"
    if len(name) < 2 or len(name) > 20:
        return "bad_length"
    # Simple charset rule: letters, digits, space, underscore, hyphen.
    if not re.fullmatch(r"[A-Za-z0-9 _\-]+", name):
        return "bad_charset"
    return None


def _claim_player_name(workdir: str, player_id: str, name: str) -> Tuple[bool, dict]:
    name = _normalize_name(name)
    err = _is_valid_claim_name(name)
    if err:
        return False, {"error": err}
    # v14: truth is changed only by tick -> queue a CLAIM_NAME command.
    # If client_request_id is not provided by caller, we derive a deterministic one.
    try:
        import hashlib
        cid = hashlib.sha256(f"CLAIM_NAME|{player_id}|{name}".encode("utf-8")).hexdigest()[:16]
    except (OSError, UnicodeDecodeError, ValueError):
        cid = f"claim_name:{player_id}:{name}"[:32]
    try:
        res = write_command(
            workdir=workdir,
            player_id=str(player_id),
            command_type="CLAIM_NAME",
            payload={"name": name},
            client_request_id=cid,
        )
    except WriterError as e:
        return False, {"error": e.code, "detail": str(e)}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print("[OPS_WARN] game_api service swallowed exception", str(e))
        return False, {"error": "write_failed", "detail": str(e)}
    return True, {"status": "queued", "player_id": str(player_id), "client_request_id": cid, "writer": res}


def _set_default_defense_tactic(workdir: str, player_id: str, tactic: str) -> Tuple[bool, dict]:
    """Set default defense tactic for a player (MAX BATTLE v1)."""
    tactic = str(tactic or "").strip()
    repo_root = Path(__file__).resolve().parents[2]
    cat = _load_battle_tactics_catalog_v1(repo_root=repo_root)
    allowed_def = _allowed_tactics_by_tag_v1(tactics_catalog=cat, tag="defense")
    if tactic and tactic not in allowed_def:
        return False, {"error": "invalid_tactic", "allowed": allowed_def}
    # v14: truth is changed only by tick -> queue a SET_DEFAULT_DEFENSE_TACTIC command.
    try:
        import hashlib
        cid = hashlib.sha256(f"SET_DEFAULT_DEFENSE_TACTIC|{player_id}|{tactic}".encode("utf-8")).hexdigest()[:16]
    except (OSError, UnicodeDecodeError, ValueError):
        cid = f"set_def_tac:{player_id}:{tactic}"[:32]
    try:
        res = write_command(
            workdir=workdir,
            player_id=str(player_id),
            command_type="SET_DEFAULT_DEFENSE_TACTIC",
            payload={"tactic": tactic},
            client_request_id=cid,
        )
    except WriterError as e:
        return False, {"error": e.code, "detail": str(e)}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print("[OPS_WARN] game_api service swallowed exception", str(e))
        return False, {"error": "write_failed", "detail": str(e)}
    return True, {"status": "queued", "player_id": str(player_id), "client_request_id": cid, "writer": res}



def _load_onboarding_flags(workdir: str) -> dict:
    wd = Path(workdir)
    p = wd / "onboarding_flags.json"
    try:
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
        else:
            obj = {"schema": "onboarding_flags_v1", "players": {}}
    except (OSError, UnicodeDecodeError, ValueError):
        obj = {"schema": "onboarding_flags_v1", "players": {}}
    if not isinstance(obj, dict):
        obj = {"schema": "onboarding_flags_v1", "players": {}}
    if not isinstance(obj.get("players"), dict):
        obj["players"] = {}
    obj.setdefault("schema", "onboarding_flags_v1")
    return obj


def _save_onboarding_flags(workdir: str, obj: dict) -> None:
    wd = Path(workdir)
    p = wd / "onboarding_flags.json"
    try:
        p.write_text(canonical_dumps(obj), encoding="utf-8")
    except (OSError, UnicodeDecodeError, ValueError):
        # best-effort stable fallback
        p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _onboarding_ack(workdir: str, player_id: str, key: str) -> Tuple[bool, dict]:
    key = str(key or "").strip()
    if not player_id:
        return False, {"error": "missing_player_id"}
    if not key:
        return False, {"error": "missing_key"}

    # Only allow keys that appear in the flow as CLIENT_ACK.
    flow = _load_onboarding_flow()
    allowed = set()
    steps = (flow.get("steps") if isinstance(flow, dict) else [])
    if isinstance(steps, list):
        for s in steps:
            if not isinstance(s, dict):
                continue
            cw = s.get("complete_when") if isinstance(s.get("complete_when"), dict) else {}
            if cw.get("type") == "CLIENT_ACK":
                k = str(cw.get("key") or "").strip()
                if k:
                    allowed.add(k)
    if allowed and key not in allowed:
        return False, {"error": "unknown_key", "allowed": sorted(allowed)}

    doc = _load_onboarding_flags(workdir)
    players = doc.get("players")
    if not isinstance(players, dict):
        players = {}
        doc["players"] = players
    rec = players.get(player_id)
    if not isinstance(rec, dict):
        rec = {}
        players[player_id] = rec
    rec[key] = True
    _save_onboarding_flags(workdir, doc)
    return True, {"ok": True, "player_id": player_id, "key": key}


# -------------------------
# NPC camps (farm loop) v0
# -------------------------

def _load_json_file(p: Path, default):
    try:
        if p.exists():
            obj = json.loads(p.read_text(encoding='utf-8'))
            return obj if isinstance(obj, dict) else default
    except (OSError, UnicodeDecodeError, ValueError) as e:
        ops_warn("json_load_failed", str(e))
        pass
    return default


def _save_json_file(p: Path, obj: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    try:
        tmp.write_text(canonical_dumps(obj), encoding='utf-8')
    except (OSError, UnicodeDecodeError, ValueError):
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding='utf-8')
    tmp.replace(p)

def _npc_tier_from_owner(owner_id: str) -> int:
    s = str(owner_id or '')
    # npc_001 -> tier 1, npc_002 -> tier 2, npc_003+ -> tier 3
    try:
        n = int(re.sub(r'\D+', '', s) or '1')
    except (OSError, UnicodeDecodeError, ValueError):
        n = 1
    if n <= 1:
        return 1
    if n == 2:
        return 2
    return 3


def _load_npc_state(workdir: str) -> dict:
    wd = Path(workdir)
    return _load_json_file(wd / 'npc_state.json', {'schema': 'npc_state_v0', 'camps': {}, 'applied_rewards': {}})


def _save_npc_state(workdir: str, st: dict) -> None:
    wd = Path(workdir)
    _save_json_file(wd / 'npc_state.json', st)


def _npc_cooldown_ticks(tier: int, *, win: bool) -> int:
    # Deterministic coarse cooldowns.
    if win:
        return 120 + int(tier) * 60
    return 60 + int(tier) * 30


def _npc_expected_difficulty(tier: int) -> str:
    return {1: 'Easy', 2: 'Normal', 3: 'Hard'}.get(int(tier), 'Normal')

def _apply_npc_reward_if_needed(workdir: str, rep: dict) -> dict:
    """Apply NPC loop side-effects exactly once per battle report.

    Implementation moved to game/mvp/npc_loop.py for testability.
    """
    try:
        from game.mvp.npc_loop import apply_npc_reward_if_needed
        if isinstance(rep, dict):
            return apply_npc_reward_if_needed(workdir, rep)
        return rep
    except (OSError, UnicodeDecodeError, ValueError):
        return rep



def _onboarding_step_index(workdir: str, player_id: str) -> Tuple[int, dict]:
    """Return (current_step_index, computed_state).

    Data-driven: uses flow.step.complete_when definitions.

    Supported complete_when types:
      - CLIENT_ACK {key}
      - STATE_CHECK {path, gte|not_null}
      - REPORT_CREATED {kind:"combat"}
    """
    flow = _load_onboarding_flow()
    steps = flow.get("steps") if isinstance(flow, dict) else []
    if not isinstance(steps, list):
        steps = []

    st = read_status_summary(workdir, player_id=player_id) if player_id else {}
    village = st.get("village") if isinstance(st.get("village"), dict) else {}
    buildings = (village.get("buildings") or {}) if isinstance(village.get("buildings"), dict) else {}
    troops = (village.get("troops") or {}) if isinstance(village.get("troops"), dict) else {}
    player = st.get("player") if isinstance(st.get("player"), dict) else {}

    # Reports
    report_files = list_reports_for_player(workdir, player_id=player_id) if player_id else []
    has_combat = False
    combat_report_id = None
    if isinstance(report_files, list):
        for fn in report_files:
            if not isinstance(fn, str):
                continue
            if fn.startswith("battle_") and fn.endswith(".json"):
                has_combat = True
                combat_report_id = fn
                break
            # fallback: read schema
            try:
                rj = read_report(workdir, fn)
                if isinstance(rj, dict) and rj.get("schema") == "report_v0":
                    has_combat = True
                    combat_report_id = fn
                    break
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("combat_report_scan_failed", str(e))
                pass

    flags_doc = _load_onboarding_flags(workdir)
    flags_players = flags_doc.get("players") if isinstance(flags_doc, dict) else {}
    flags = flags_players.get(str(player_id)) if isinstance(flags_players, dict) else {}
    if not isinstance(flags, dict):
        flags = {}

    def _get_path(path: str):
        path = str(path or "")
        if not path:
            return None
        if path == "village.buildings.farm.level":
            b = buildings.get("farm")
            if isinstance(b, dict):
                return int(b.get("level") or 0)
            try:
                return int(b or 0)
            except (OSError, UnicodeDecodeError, ValueError):
                return 0
        if path == "village.troops.militia":
            try:
                return int(troops.get("militia") or 0)
            except (OSError, UnicodeDecodeError, ValueError):
                return 0
        if path == "player.name":
            v = str(player.get("name") or "").strip()
            return v
        return None

    completed: dict = {}
    required_ids: list[str] = []

    for s in steps:
        sid = (s.get("id") if isinstance(s, dict) else None) or ""
        if not sid:
            continue
        stype = (s.get("type") if isinstance(s, dict) else None) or ""
        if str(stype).upper() != "OPTIONAL":
            required_ids.append(sid)

        cw = s.get("complete_when") if isinstance(s, dict) and isinstance(s.get("complete_when"), dict) else {}
        cwt = str(cw.get("type") or "").strip()

        ok = False
        if cwt == "CLIENT_ACK":
            k = str(cw.get("key") or "").strip()
            ok = bool(flags.get(k)) if k else False
        elif cwt == "STATE_CHECK":
            path = cw.get("path")
            v = _get_path(str(path or ""))
            if "gte" in cw:
                try:
                    ok = (v is not None) and (int(v) >= int(cw.get("gte") or 0))
                except (OSError, UnicodeDecodeError, ValueError):
                    ok = False
            elif cw.get("not_null") is True:
                ok = v is not None and str(v).strip() != ""
            else:
                ok = False
        elif cwt == "REPORT_CREATED":
            kind = str(cw.get("kind") or "").strip()
            if kind == "combat":
                ok = bool(has_combat)
        else:
            # unknown completion type => not completed
            ok = False

        completed[sid] = bool(ok)

    # Determine current step index: first incomplete REQUIRED step.
    cur = 0
    all_done = True
    first_incomplete_idx = None
    for idx, s in enumerate(steps):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or "")
        if not sid:
            continue
        stype = str(s.get("type") or "").upper()
        if stype == "OPTIONAL":
            continue
        if not completed.get(sid, False):
            all_done = False
            first_incomplete_idx = idx
            break

    if first_incomplete_idx is not None:
        cur = first_incomplete_idx
    else:
        # If all required done, set current to last step (for UI), or 0 if none.
        cur = (len(steps) - 1) if steps else 0

    return cur, {
        "status": st,
        "completed": completed,
        "all_done": bool(all_done),
        "reports": report_files if isinstance(report_files, list) else [],
        "combat_report_id": combat_report_id,
        "flags": flags,
    }



def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _default_client_request_id(body: Dict[str, Any]) -> str:
    # Deterministic fallback if caller doesn't provide one.
    h = hashlib.sha1(_canonical_json(body).encode("utf-8")).hexdigest()
    return f"api_{h[:16]}"


_LAST_ACTION_PLAYER_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


# R15 KROK 0a — server-boot cache-bust token. See _serve_static_if_configured.
_CACHE_BUST_TOKEN = f"b{int(time.time() * 1000)}"
# Match ?v=<anything-except-quote-or-hash-or-amp> — the token used in play.html
# <script src="js/x.js?v=v708"> / <link href="foo.css?v=v708"> patterns.
_CACHE_BUST_RE = re.compile(rb'\?v=[^"\'#& ]+')


def _rewrite_cache_bust(html_bytes: bytes) -> bytes:
    """Rewrite every `?v=<static>` in HTML to `?v=<boot_token>` so every
    server restart forces the browser to fetch fresh JS/CSS instead of
    replaying the last tab's in-memory JS. The token is stable within
    one server process (a single-page reload gets consistent URLs) and
    changes on every restart (a fresh launcher run gets a new token)."""
    replacement = f"?v={_CACHE_BUST_TOKEN}".encode("utf-8")
    return _CACHE_BUST_RE.sub(replacement, html_bytes)


def _last_action_report_filename(player_id: str) -> str:
    pid = str(player_id or "").strip()
    if not _LAST_ACTION_PLAYER_ID_RE.fullmatch(pid):
        raise ValueError("invalid_player_id")
    return f"last_action_{pid}.json"


def _get_client_request_id_or_fail(body: Dict[str, Any]) -> str:
    """Return client_request_id.

    Baseline rule (P2): client_request_id is REQUIRED for idempotent client behavior.
    Dev exception: when AURION_DEV_MODE=1, we allow deterministic fallback.
    """
    rid = str(body.get("client_request_id") or "").strip()
    if rid:
        return rid
    if str(os.environ.get("AURION_DEV_MODE") or "").strip() == "1":
        return _default_client_request_id(body)
    raise ValueError("missing_client_request_id")


def _session_secret() -> bytes:
    s = str(os.environ.get("AURION_SESSION_SECRET", "")).strip()
    if not s:
        # Default dev secret (public beta MUST set env). Not game logic.
        s = "dev_secret_change_me"
    return s.encode("utf-8")


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * ((4 - (len(s) % 4)) % 4)
    return base64.urlsafe_b64decode((s + pad).encode("ascii"))


def make_session_token(player_id: str, *, current_tick: int, ttl_ticks: int) -> str:
    """Stateless session token (HMAC) for public web beta.

    Payload includes player_id and expiry tick.
    This is security plumbing, not game determinism.
    """
    payload = {
        "player_id": str(player_id),
        "iat_tick": int(current_tick),
        "exp_tick": int(current_tick) + int(ttl_ticks),
    }
    body = _canonical_json(payload).encode("utf-8")
    sig = hmac.new(_session_secret(), body, hashlib.sha256).digest()
    return _b64url(body) + "." + _b64url(sig)


def decode_session_token(token: str, *, current_tick: int) -> Optional[dict]:
    try:
        t = str(token or "").strip()
        if not t or "." not in t:
            return None
        a, b = t.split(".", 1)
        body = _b64url_decode(a)
        sig = _b64url_decode(b)
        exp_sig = hmac.new(_session_secret(), body, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, exp_sig):
            return None
        payload = json.loads(body.decode("utf-8"))
        if not isinstance(payload, dict):
            return None
        exp_tick = int(payload.get("exp_tick") or 0)
        if exp_tick and int(current_tick) > exp_tick:
            return None
        return payload
    except (OSError, UnicodeDecodeError, ValueError):
        return None


def verify_session_token(token: str, player_id: str, *, current_tick: int) -> bool:
    payload = decode_session_token(token, current_tick=current_tick)
    if not isinstance(payload, dict):
        return False
    return str(payload.get("player_id") or "") == str(player_id)


@dataclass(frozen=True)
class _ServerConfig:
    """Config for local test server helper.

    Backwards compatible:
      - older call sites use workdir=...
      - newer tests use host/port/work_root
    """

    host: str = "127.0.0.1"
    port: int = 0
    work_root: str | None = None
    workdir: str | None = None
    web_root: Optional[Path] = None

    def __post_init__(self) -> None:
        # Prefer explicit workdir, fall back to work_root for test compatibility.
        wd = self.workdir if self.workdir is not None else self.work_root
        if wd is None:
            raise TypeError("_ServerConfig requires workdir or work_root")
        object.__setattr__(self, "workdir", str(wd))
        object.__setattr__(self, "work_root", str(wd))


class _GameAPIHandler(http.server.BaseHTTPRequestHandler):
    server_version = "AurionGameAPI/1.0"

    def handle_one_request(self) -> None:
        """Fail closed with a JSON error instead of dropping the socket.

        We intentionally do NOT use broad catch-all exception clauses here.
        The goal is to catch the failure modes that most often surface as
        RemoteDisconnected in the pytest HTTP flows.
        """
        try:
            return super().handle_one_request()
        except (
            OSError,
            UnicodeDecodeError,
            ValueError,
            TypeError,
            KeyError,
            RuntimeError,
            AssertionError,
            json.JSONDecodeError,
        ) as e:
            # Best-effort: produce a stable error_id to help correlate with logs.
            tick = -1
            try:
                tick = int(self._current_tick() or -1)
            except (OSError, ValueError, TypeError):
                tick = -1
            path = str(getattr(self, "path", "") or "")
            meth = str(getattr(self, "command", "") or "")
            msg = f"{e.__class__.__name__}: {e}"
            h = hashlib.sha256(f"{tick}|{meth}|{path}|{msg}".encode("utf-8")).hexdigest()
            error_id = h[:12]
            ops_warn("game_api_unhandled_request_error", f"{error_id} {meth} {path} {msg}")
            try:
                _append_game_api_error_jsonl(
                    workdir=self._cfg.workdir,
                    rec={
                        "schema": "game_api_error_v1",
                        "error_id": error_id,
                        "tick": tick,
                        "method": meth,
                        "path": path,
                        "error_type": e.__class__.__name__,
                        "error": str(e),
                    },
                )
            except (OSError, ValueError, TypeError):
                # Never rethrow from the rescue path.
                return
            try:
                # If nothing has been written yet, return a JSON payload.
                self._send_json(
                    500,
                    {
                        "ok": False,
                        "error": "internal_error",
                        "error_id": error_id,
                        "hint": "See .aurion/logs/game_api_errors.jsonl",
                    },
                )
            except (OSError, ValueError, TypeError):
                # As a last resort, just close.
                return

    def _is_open_beta_mode(self) -> bool:
        return str(os.environ.get("AURION_MODE") or "").strip() == "open_beta"

    def _is_public_mode(self) -> bool:
        v = str(os.environ.get("AURION_PUBLIC_MODE", "")).strip().lower()
        return v in ("1", "true", "yes", "on")

    def _serve_static_if_configured(self) -> bool:
        """Serve Web UI static files when configured (single-origin mode).

        - Only handles non-API paths.
        - Enforces path containment (blocks traversal).
        - Provides SPA fallback to index.html.
        """
        root = self._cfg.web_root
        if root is None:
            return False
        if self.path.startswith("/api/"):
            return False
        rel = self.path.split("?", 1)[0].split("#", 1)[0]
        if rel in ("", "/"):
            rel = "/index.html"
        try:
            target = (root / rel.lstrip("/")).resolve()
            target.relative_to(root)
        except (OSError, UnicodeDecodeError, ValueError):
            return False
        if not target.exists() or not target.is_file():
            # SPA fallback, but never crash the whole server on missing files.
            target = (root / "index.html").resolve()
            if not target.exists() or not target.is_file():
                self.send_response(404)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"Web UI is not installed in configured --web-root. Missing index.html\n")
                return True
        try:
            data = target.read_bytes()
        except OSError:
            self.send_response(500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Failed to read Web UI file.\n")
            return True
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        # R15 KROK 0a — cache-bust HTML asset URLs with a per-server-boot
        # token. Root cause of the "green tests, broken for owner" pattern
        # that recurred 3× across R11..R14: server sends Cache-Control
        # no-store correctly, but the static `?v=v708` token in play.html
        # never changed across launcher restarts. Owner's browser tab
        # already had the OLD JS in its JS-engine memory cache (not the
        # HTTP cache — no-store handles that layer). On server restart,
        # the tab kept executing stale code. Fix: rewrite every `?v=v708`
        # (and any `?v=...` on script/link href attrs) in play.html to
        # `?v=<boot_token>` on the fly, so every launcher boot forces the
        # browser to fetch fresh JS/CSS. Boot token = process start time
        # (module-level singleton computed once per server process).
        if ctype.startswith("text/html"):
            data = _rewrite_cache_bust(data)
        self.send_response(200)
        if ctype.startswith("text/html"):
            self._send_security_headers_if_needed(ctype, html_bytes=data)
        else:
            self._send_security_headers_if_needed(ctype)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        # Prevent browser caching of UI assets. Stale JS is the #1 cause of
        # "UI crashed" reports after upgrades when the server is restarted.
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        self.wfile.write(data)
        return True

    def _cors_allowed_origin(self) -> Optional[str]:
        """Allow browser access from local Web UI.

        Default allowlist is localhost UI ports.
        Override via AURION_WEB_CORS_ORIGINS="http://host:port,https://host:port".
        """
        origin = str(self.headers.get("Origin") or "").strip()
        if not origin:
            return None
        raw = str(os.environ.get("AURION_WEB_CORS_ORIGINS", "")).strip()
        if raw:
            allow = {o.strip() for o in raw.split(",") if o.strip()}
        else:
            allow = {
                "http://127.0.0.1:8088",
                "http://localhost:8088",
                "http://127.0.0.1:8080",
                "http://localhost:8080",
                # AAA portal launcher
                "http://127.0.0.1:7070",
                "http://localhost:7070",
                # Dev preview static server
                "http://127.0.0.1:7777",
                "http://localhost:7777",
                # Direct game UI origin
                "http://127.0.0.1:8098",
                "http://localhost:8098",
            }
        return origin if origin in allow else None

    def _require_token_if_configured(self) -> bool:
        """Minimal LAN safety gate.

        If AURION_WEB_TOKEN is set, all POST requests must include matching
        X-AURION-TOKEN header.
        """
        token = str(os.environ.get("AURION_WEB_TOKEN", "")).strip()
        if not token:
            return True
        got = str(self.headers.get("X-AURION-TOKEN") or "").strip()
        return got == token

    def _require_admin_token_if_configured(self) -> bool:
        """Protected-actions gate (MVP).

        For dangerous endpoints (dev/admin), require an admin token.

        Token sources (ops-only):
          - env: AURION_ADMIN_TOKEN
          - workdir file: ops/secrets/admin_token.txt

        Header:
          - X-AURION-ADMIN
        """
        token = str(os.environ.get("AURION_ADMIN_TOKEN", "")).strip()
        if not token:
            try:
                p = Path(self._get_workdir()) / "ops" / "secrets" / "admin_token.txt"
                if p.exists():
                    token = p.read_text(encoding="utf-8").strip()
            except (OSError, UnicodeDecodeError, ValueError):
                token = ""
        if not token:
            # Open beta must require explicit admin token.
            if self._is_open_beta_mode():
                return False
            # Not configured => allow.
            return True
        got = str(self.headers.get("X-AURION-ADMIN") or "").strip()
        return got == token

    def _session_token_header(self) -> str:
        return str(self.headers.get("X-AURION-SESSION") or "").strip()

    def _require_session_for_write(self, player_id: str) -> bool:
        """Public beta hardening.

        If request is not Telegram-authenticated and not localhost, require a valid
        session token for the given player_id.
        """
        # Internal local bot can always write.
        if self._is_internal_local_bot():
            return True
        # Localhost DEV web mode stays frictionless unless open beta mode is enabled.
        if self._is_localhost() and not self._is_open_beta_mode():
            return True
        # If Telegram initData is present and verified, allow.
        try:
            uid = self._get_verified_tg_user_id()
            if uid is not None:
                return True
        except (OSError, UnicodeDecodeError, ValueError) as e:
            ops_warn("tg_user_verify_failed", str(e))
            pass
        tok = self._session_token_header()
        return verify_session_token(tok, str(player_id), current_tick=self._current_tick())

    def _guard_private_player_read(self, player_id: str) -> bool:
        """Private player-scoped GET: Origin policy + session/TG/localhost contract."""
        if self._reject_bad_origin_for_write():
            return False
        if not self._require_session_for_write(player_id):
            self._send_json(403, {"error": "unauthorized"})
            return False
        return True

    def _reject_bad_origin_for_write(self) -> bool:
        """Origin policy: if Origin header is present and not allowlisted -> reject."""
        origin = str(self.headers.get("Origin") or "").strip()
        if not origin:
            return False
        if self._cors_allowed_origin() is None:
            self._send_json(403, {"error": "bad_origin", "origin": origin})
            return True
        return False

    def _send_cors_headers_if_needed(self) -> None:
        ao = self._cors_allowed_origin()
        if ao:
            self.send_header("Access-Control-Allow-Origin", ao)
            self.send_header("Vary", "Origin")
            self.send_header(
                "Access-Control-Allow-Headers",
                "Content-Type, X-TG-InitData, X-TG-UserId, X-AURION-BOT, X-AURION-TOKEN, X-AURION-SESSION, X-AURION-ADMIN",
            )
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")


    def _send_security_headers_if_needed(self, content_type: str, html_bytes: Optional[bytes] = None) -> None:
        # Minimal safe headers for browsers.
        # Keep policy permissive enough for Telegram WebView and local dev.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        # Harden cross-origin features. (No tracking cohorts.)
        self.send_header("Permissions-Policy", "interest-cohort=()")
        # CSP only for HTML documents (avoid breaking JS modules / local tooling).
        if content_type.startswith("text/html"):
            # Strict CSP: allow self + inline <script> blocks by hash (no unsafe-inline).
            # If html_bytes isn't available, fall back to a safe minimal policy.
            csp = _csp_header_for_html_bytes(html_bytes) if html_bytes is not None else (
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self'; connect-src 'self'; frame-ancestors 'self'; base-uri 'self'"
            )
            self.send_header("Content-Security-Policy", csp)

    def __init__(self, *args: Any, **kwargs: Any):
        self._cfg: _ServerConfig = kwargs.pop("cfg")
        super().__init__(*args, **kwargs)

    def _resolve_workdir(self, u: "urllib.parse.ParseResult", player_id: str) -> str:
        """Resolve workdir for a request.

        The MVP runtime is single-workdir. Some endpoints were refactored to
        call this helper but it went missing, causing handler crashes.

        We keep the signature to allow future per-player sharding, but for now
        it simply returns the configured workdir.
        """
        return str(self._get_workdir())

    def _game_me_like_payload(self, u: "urllib.parse.ParseResult", player_id: str) -> Dict[str, Any]:
        """Canonical UI bootstrap payload.

        This backs both:
          - /api/game/doctor (legacy)
          - /api/game/me     (Web UI)
        """
        workdir = self._resolve_workdir(u, player_id=str(player_id))
        status = read_status_summary(workdir, player_id=str(player_id))
        reports = list_reports_for_player(workdir, player_id=str(player_id))

        # Lightweight inbox scan (deterministic, bounded).
        events_path = Path(workdir) / "events.jsonl"
        last_rejected = None
        next_cursor = 0
        if events_path.exists():
            try:
                lines = events_path.read_text(encoding="utf-8").splitlines()
                next_cursor = len(lines)
                for raw in reversed(lines[-5000:]):
                    raw = (raw or "").strip()
                    if not raw:
                        continue
                    try:
                        ev = json.loads(raw)
                    except (OSError, UnicodeDecodeError, ValueError):
                        continue
                    if ev.get("type") != "COMMAND_REJECTED":
                        continue
                    payload = ev.get("payload") or {}
                    if str(payload.get("player_id") or "") != str(player_id):
                        continue
                    last_rejected = {
                        "execute_tick": ev.get("execute_tick"),
                        "id": ev.get("id"),
                        "type": ev.get("type"),
                        "payload": payload,
                    }
                    break
            except (OSError, UnicodeDecodeError, ValueError):
                # Must never crash the API
                last_rejected = {"error": "events_scan_failed"}

        return {
            "ok": True,
            "player_id": str(player_id),
            "workdir": str(workdir),
            "village_id": status.get("village_id"),
            "has_village": bool(status.get("village_id")),
            "tick": int(status.get("tick") or 0),
            "last_rejected": last_rejected,
            "inbox_cursor": next_cursor,
            "reports_count": len(reports),
        }

    # --- plumbing

    def log_message(self, fmt: str, *args: Any) -> None:
        # keep default formatting but reduce noise in tests (still deterministic)
        super().log_message(fmt, *args)

    def _send_json(self, code: int, payload: Any) -> None:
        # Standardize rejection payloads: add reason_code/reason_text for error responses
        if isinstance(payload, dict) and "error" in payload:
            error_code = payload.get("error")
            if isinstance(error_code, str):
                payload["reason_code"] = error_code
                payload["reason_text"] = explain_refusal(error_code)
        data = _canonical_json(payload).encode("utf-8")
        self.send_response(code)
        self._send_cors_headers_if_needed()
        self._send_security_headers_if_needed("application/json")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        # Prevent browsers/intermediaries from caching API responses. UI refresh
        # logic is explicit; caching can cause confusing stale state.
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        # Keep-alive can leave request handler threads alive longer than needed.
        # For API-style usage (and especially test servers), explicitly close the
        # connection after the response.
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        # Browser clients may abort in-flight requests (navigation/refresh).
        # Do not crash the handler thread on Windows when the socket is closed.
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    def do_OPTIONS(self) -> None:
        # CORS preflight for browsers
        self.send_response(204)
        self._send_cors_headers_if_needed()
        self._send_security_headers_if_needed("application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def _read_json_body(self) -> Dict[str, Any]:
        n = int(self.headers.get("Content-Length") or "0")
        if n <= 0:
            return {}
        raw = self.rfile.read(n)
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            raise ValueError(f"invalid_json: {e}") from e
        if not isinstance(obj, dict):
            raise ValueError("invalid_json: body must be an object")
        return obj

    def _get_workdir(self) -> str:
        sid = None
        try:
            sid = getattr(self, "_request_session_id", None)
        except (OSError, UnicodeDecodeError, ValueError):
            sid = None
        return resolve_workdir_for_session(self._cfg.workdir, sid)

    def _get_poi_context(self, workdir: str | None = None):
        from game.world.map_poi_resolver_v1 import PoiResolverContext

        wd = str(workdir or self._get_workdir())
        cache = getattr(self, "_poi_ctx_by_workdir", None)
        if not isinstance(cache, dict):
            cache = {}
            self._poi_ctx_by_workdir = cache
        ctx = cache.get(wd)
        if ctx is None:
            ctx = PoiResolverContext.from_workdir(wd)
            cache[wd] = ctx
        return ctx

    def _get_tile_world_aware(self, x: int, y: int, seed: Any, *, workdir: str | None = None) -> Dict[str, Any]:
        return get_tile(int(x), int(y), str(seed), poi_context=self._get_poi_context(workdir))

    def _load_world(self) -> Dict[str, Any]:
        p = Path(self._get_workdir()) / "world.json"
        if not p.exists():
            return {}
        # Robustness: UI/launcher endpoints call into tick helpers early.
        # If world.json is partially written/corrupt, do NOT crash the handler
        # (browser would see ERR_EMPTY_RESPONSE). Fail closed to empty world.
        try:
            raw = p.read_text(encoding="utf-8")
            return json.loads(raw)
        except (OSError, UnicodeDecodeError, ValueError, TypeError):
            return {}

    def _current_tick(self) -> int:
        world = self._load_world()
        return int((world.get("tick") or 0) if isinstance(world, dict) else 0)

    def _tick_interval_seconds(self) -> float:
        world = self._load_world()
        params = (world.get("params") or {}) if isinstance(world, dict) else {}
        ti = params.get("tick_interval_seconds") if isinstance(params, dict) else None
        if ti is None and isinstance(world, dict):
            ti = world.get("tick_interval_seconds")
        try:
            v = float(ti or 1.0)
        except (OSError, UnicodeDecodeError, ValueError, TypeError):
            v = 1.0
        return max(1e-6, float(v))

    def _session_ttl_ticks(self) -> int:
        raw = str(os.environ.get("AURION_SESSION_TTL_TICKS", "")).strip()
        if raw:
            try:
                return max(1, int(raw))
            except (OSError, UnicodeDecodeError, ValueError, TypeError):
                return 1
        # Default: 14 days worth of ticks.
        seconds = 60 * 60 * 24 * 14
        return max(1, int(round(float(seconds) / self._tick_interval_seconds())))

    def _load_json(self, rel: str, default: Any) -> Any:
        p = Path(self._get_workdir()) / rel
        if not p.exists():
            return default
        return json.loads(p.read_text(encoding="utf-8"))

    def _save_json(self, rel: str, obj: Any) -> None:
        wd = Path(self._get_workdir())
        wd.mkdir(parents=True, exist_ok=True)
        p = wd / rel
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(_canonical_json(obj), encoding="utf-8")
        tmp.replace(p)

    def _append_jsonl(self, rel: str, obj: Any) -> None:
        wd = Path(self._get_workdir())
        wd.mkdir(parents=True, exist_ok=True)
        p = wd / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        line = _canonical_json(obj)
        with p.open("a", encoding="utf-8") as f:
            f.write(line)
            f.write("\n")

    def _stable_id(self, prefix: str, *parts: Any) -> str:
        s = "|".join([prefix] + [str(p) for p in parts])
        h = hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]
        return f"{prefix}_{h}"

    def _is_localhost(self) -> bool:
        ip = (self.client_address[0] if self.client_address else "") or ""
        return ip in ("127.0.0.1", "::1")

    def _is_internal_local_bot(self) -> bool:
        """Local internal access for Telegram bot routing.

        The Telegram bot cannot present Telegram WebApp initData, so we allow
        localhost-only, read-only calls when X-AURION-BOT: 1 is present.
        """
        return self._is_localhost() and str(self.headers.get("X-AURION-BOT") or "") == "1"

    def _get_verified_tg_user_id(self) -> Optional[str]:
        """Return Telegram user id as string if verified, else None.

        - Preferred: X-TG-InitData (Telegram WebApp initData) -> verified with bot token.
        - Dev fallback: X-TG-UserId (spoofable), ONLY allowed on localhost when
          AURION_DEV_ALLOW_TG_SPOOF != "0".
        - Dev no-auth: If no auth headers, allowed ONLY on localhost when
          AURION_DEV_ALLOW_NO_AUTH != "0".
        """
        init_data = self.headers.get("X-TG-InitData")
        if init_data:
            token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
            if not token:
                raise ValueError("TELEGRAM_BOT_TOKEN missing")
            data = verify_init_data(str(init_data), token)
            if "user" not in data:
                raise ValueError("initData missing user")
            try:
                u = json.loads(data["user"])
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                raise ValueError(f"initData user json invalid: {e}") from e
            uid = u.get("id")
            if uid is None:
                raise ValueError("initData user.id missing")
            return str(uid)

        # Beta mode: require real Telegram WebApp initData (no spoof headers).
        # Exception: local internal bot for routing.
        if os.environ.get("AURION_REQUIRE_TG_INITDATA", "0") == "1" and not self._is_internal_local_bot():
            raise ValueError("missing_initData")

        # Dev fallback: spoofable header, only on localhost.
        h = self.headers.get("X-TG-UserId")
        if h is not None and str(h).strip() != "":
            if (not self._is_localhost()) or (os.environ.get("AURION_DEV_ALLOW_TG_SPOOF", "1") == "0"):
                raise ValueError("dev_spoof_header_not_allowed")
            return str(int(str(h).strip()))

        # Dev no-auth for local tooling/tests.
        if self._is_localhost() and os.environ.get("AURION_DEV_ALLOW_NO_AUTH", "1") != "0":
            return None

        raise ValueError("missing_auth")

    def _tg_guard_player(self, player_id: str) -> Optional[str]:
        """Enforce that player_id matches verified Telegram identity when available."""
        try:
            uid = self._get_verified_tg_user_id()
        except ValueError as e:
            # Public web beta may use session token instead of Telegram initData.
            tok = str(self.headers.get("X-AURION-SESSION") or "").strip()
            if tok and verify_session_token(tok, str(player_id), current_tick=self._current_tick()):
                return None
            if str(e) == "missing_initData":
                return "missing initData"
            return "unauthorized"

        # If no-auth dev mode (uid is None), allow any player_id.
        if uid is None:
            return None

        expected = player_id_from_telegram_user(int(uid))
        if player_id != expected:
            return "player_id_mismatch"
        return None

    def _resolve_player_id(self, body: Dict[str, Any]) -> str:
        """Resolve player_id from verified Telegram identity or request body."""
        try:
            uid = self._get_verified_tg_user_id()
        except ValueError:
            uid = None
        if uid is not None:
            return player_id_from_telegram_user(int(uid))
        # dev/no-auth: accept explicit player_id from body
        return str(body.get("player_id") or "")

    # --- routes

    def do_GET(self) -> None:
        if self._serve_static_if_configured():
            return
        u = urlparse(self.path)
        # Tick-based rate-limit context (no wall-clock).
        _set_rate_limit_context(
            self._current_tick(),
            self._tick_interval_seconds(),
            self._session_token_header(),
            self._get_workdir(),
        )
        # P51: session-aware dev API. Allow switching workdir by session_id.
        q_all = parse_qs(u.query)
        body: Dict[str, Any] = {"player_id": (q_all.get("player_id") or [""])[0]}
        self._request_session_id = (q_all.get("session_id") or [None])[0]
        path = u.path
        # Backward/short aliases.
        # Keep these to reduce friction for ad-hoc smoke tests and older docs.
        if path == "/api/status":
            path = "/api/health"
        if path == "/api/game/state":
            path = "/api/game/status"
        # Backward/short alias: keep one implementation (/api/game/reports).
        if path == "/api/reports":
            path = "/api/game/reports"
        elif path.startswith("/api/reports/"):
            path = "/api/game/reports/" + path[len("/api/reports/"):]

        # -----------------------------------------------------------------
        # Open Beta entrypoint is POST-only.
        # -----------------------------------------------------------------
        # The Web UI calls /api/game/beta/start via POST.
        # When a user manually hits this endpoint (GET), return an explicit
        # method error instead of a generic 404.
        if path in ("/api/game/beta/start", "/api/game/session/start"):
            self._send_json(
                405,
                {
                    "error": "method_not_allowed",
                    "reason_code": "method_not_allowed",
                    "reason_text": "Use POST for beta/start",
                    "use": "POST /api/game/beta/start",
                },
            )
            return

        if path == "/api/game/meta/hud":
            q = parse_qs(u.query)
            player_id = str((q.get("player_id") or [""])[0]).strip()
            if not player_id:
                player_id = str(body.get("player_id") or "").strip()
            from game.mvp.hud_v1 import build_hud_response_v1

            resp = build_hud_response_v1(workdir=self._get_workdir(), player_id=player_id)
            self._send_json(200, resp)
            return

        if path == "/api/game/export":
            q = parse_qs(u.query)
            stage = str((q.get("stage") or [""])[0]).strip() or "MVP_READY"
            work_root = Path(self._get_workdir())
            repo_root = _repo_root()
            try:
                repo_r = repo_root.resolve()
                work_r = work_root.resolve()
            except (OSError, RuntimeError, ValueError):
                repo_r = repo_root
                work_r = work_root
            if work_r == repo_r or repo_r in work_r.parents:
                self._send_json(400, {
                    'ok': False,
                    'reason': 'work_root_inside_repo_root',
                    'work_root': str(work_r),
                    'repo_root': str(repo_r),
                })
                return
            resp = build_game_export_response_v1(repo_root=repo_root, work_root=work_root, stage=stage)
            if isinstance(resp, dict) and "error" in resp:
                err_obj = resp.get("error")
                # Structured contract violation.
                if isinstance(err_obj, dict) and str(err_obj.get("code") or "") == "contract_violation":
                    self._send_json(409, {
                        "status": "error",
                        "code": "contract_violation",
                        "reason": str(err_obj.get("reason") or "contract_violation"),
                        "details": list(err_obj.get("details") or []),
                    })
                    return

                err = str(err_obj or "")
                # Contract-driven stage whitelist: hard 400.
                if err in ("game_export_stage_not_allowed",):
                    self._send_json(400, {"error": err, "code": err})
                else:
                    self._send_json(500, {"error": err, "code": err})
                return
            self._send_json(200, resp)
            return

        if path == "/api/game/onboarding/state":
            q = parse_qs(u.query)
            player_id = str((q.get("player_id") or [""])[0]).strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"
            rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
            if rl_ip:
                # Soft-fail: avoid 429 retry storms in UI.
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "code": "ONB_RATE_LIMIT_IP",
                    "note": "Onboarding advance IP throttled; try again shortly.",
                    "applied": [],
                })
                return

            flow = _load_onboarding_flow()
            step_i, comp = _onboarding_step_index(self._get_workdir(), player_id)
            steps = flow.get("steps") if isinstance(flow, dict) else []
            if not isinstance(steps, list):
                steps = []
            steps_total = len(steps)

            done = bool(comp.get("all_done")) if isinstance(comp, dict) else False
            # 1-based step for UI
            step_num = (int(step_i) + 1) if steps_total > 0 and not done else int(steps_total)

            cur_step = {}
            if steps_total > 0 and not done:
                idx = max(0, min(int(step_i), steps_total - 1))
                cur_step = steps[idx] if isinstance(steps[idx], dict) else {"id": str(steps[idx])}

            # Minimal UI directives (frontend may ignore)
            ui_directives = []
            sid = cur_step.get("id") if isinstance(cur_step, dict) else None
            if sid == "build_farm":
                ui_directives = [{"type": "FOCUS", "panel": "village"}, {"type": "HIGHLIGHT", "selector": "#b_farm"}]
            elif sid == "open_map":
                ui_directives = [{"type": "FOCUS", "panel": "map"}]
            elif sid == "view_report_replay":
                ui_directives = [{"type": "FOCUS", "panel": "reports"}]

            self._send_json(200, {
                "ok": True,
                "flow_id": flow.get("flow_id", "onboarding_v1") if isinstance(flow, dict) else "onboarding_v1",
                "step": int(step_num),
                "steps_total": int(steps_total),
                "status": "DONE" if done else "IN_PROGRESS",
                "current": cur_step,
                "completed": comp.get("completed", {}) if isinstance(comp, dict) else {},
                "ui_directives": ui_directives,
            })
            return

        from clients.game_api.ops_route import handle_ops_get as _hog
        if _hog(self, path, u):
            return

        if path == "/api/game/ops/key_audit":
            _parsed = urlparse(self.path)
            qs = parse_qs(_parsed.query)
            try:
                limit = int((qs.get("limit") or ["50"])[0])
            except (TypeError, ValueError):
                limit = 50
            if limit < 1:
                limit = 1
            if limit > 200:
                limit = 200
            resp = tail_key_audit(self._get_workdir(), limit=limit)
            items = resp.get("items")
            if isinstance(items, list):
                items = list(reversed(items))  # newest-first for UI
            else:
                items = []
            self._send_json(200, {"ok": True, "items": items})
            return


        if path == "/api/game/ops/key_economy":
            # Lightweight read-only endpoint used by Season/Meta panel.
            # Provides key economy stats if tracking is enabled; never writes truth.
            _parsed = urlparse(self.path)
            qs = parse_qs(_parsed.query)
            try:
                from game.mvp.world_config import load_world_config
                cfg = load_world_config(str(self._get_workdir()))
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                cfg = {}
            pve = cfg.get("pve") if isinstance(cfg, dict) else {}
            if not isinstance(pve, dict):
                pve = {}
            enabled = bool(pve.get("track_key_economy"))
            w = self._load_world()
            data = None
            if enabled and isinstance(w, dict):
                ke = w.get("key_economy")
                if isinstance(ke, dict):
                    data = ke
            self._send_json(200, {"ok": True, "enabled": enabled, "data": data})
            return

        if path == "/api/game/alliance_wars":
            # Minimal read-only endpoint for Season/Meta panel.
            # Returns alliance war list for a player (deterministic sort by war_id).
            _parsed = urlparse(self.path)
            qs = parse_qs(_parsed.query)
            pid = str((qs.get("player_id") or [""])[0] or "").strip()
            workdir = self._get_workdir()

            # player alliance membership + role
            try:
                from game.mvp.alliances import load_alliances, get_member_tag
                alliances_doc = load_alliances(str(workdir))
                tag = get_member_tag(str(workdir), pid) if pid else None
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                alliances_doc = {}
                tag = None

            role = None
            if tag and isinstance(alliances_doc, dict):
                a_map = alliances_doc.get("alliances")
                if isinstance(a_map, dict):
                    a = a_map.get(str(tag))
                    if isinstance(a, dict):
                        roles = a.get("roles")
                        if isinstance(roles, dict):
                            r = roles.get(pid)
                            if isinstance(r, str) and r:
                                role = r

            # wars doc
            try:
                from game.mvp.alliance_wars import normalize_alliance_wars, empty_alliance_wars
                wars_doc_raw = _read_json_file(workdir / "alliance_wars.json") or empty_alliance_wars()
                wars_doc = normalize_alliance_wars(wars_doc_raw)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                from game.mvp.alliance_wars import empty_alliance_wars
                wars_doc = empty_alliance_wars()

            items = []
            declared_n = 0
            active_n = 0
            if tag and isinstance(wars_doc, dict):
                wars_map = wars_doc.get("wars")
                if isinstance(wars_map, dict):
                    for wid, w in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
                        if not isinstance(w, dict):
                            continue
                        at = str(w.get("attacker_tag") or "")
                        dt = str(w.get("defender_tag") or "")
                        if str(tag) not in (at, dt):
                            continue
                        status = str(w.get("status") or "")
                        if status == "declared":
                            declared_n += 1
                        if status == "active":
                            active_n += 1
                        opponent = dt if str(tag) == at else at
                        side = "attacker" if str(tag) == at else "defender"
                        can_manage = bool(role in ("leader", "officer"))
                        can_accept = bool(can_manage and side == "defender" and status == "declared")
                        can_surrender = bool(can_manage and status in ("declared", "active"))
                        items.append({
                            "war_id": str(wid),
                            "attacker_tag": at,
                            "defender_tag": dt,
                            "opponent_tag": str(opponent),
                            "side": str(side),
                            "goal": str(w.get("goal") or ""),
                            "status": status,
                            "declared_tick": w.get("declared_tick"),
                            "active_tick": w.get("active_tick"),
                            "ended_tick": w.get("ended_tick"),
                            "winner_tag": w.get("winner_tag"),
                            "end_reason": w.get("end_reason"),
                            "can_accept": can_accept,
                            "can_surrender": can_surrender,
                        })

            out = {
                "ok": True,
                "player_tag": str(tag) if tag else None,
                "player_role": str(role) if role else None,
                "counts": {"declared": int(declared_n), "active": int(active_n)},
                "items": items,
            }
            self._send_json(200, out)
            return
        if path == "/api/game/territory":
            q = parse_qs(u.query)
            player_id = str((q.get("player_id") or [""])[0]).strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return

            # Deterministic territory summary: number of claimed tiles owned by player.
            try:
                tiles_doc = self._load_json("tiles.json", {"schema": "tiles_v0", "owners": {}})
                owners = tiles_doc.get("owners") if isinstance(tiles_doc, dict) else {}
                if not isinstance(owners, dict):
                    owners = {}
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                owners = {}

            owned = 0
            if owners:
                for k in sorted(owners.keys()):
                    try:
                        if str(owners.get(k) or "") == player_id:
                            owned += 1
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                        continue

            cap = 20
            owned_capped = owned if owned <= cap else cap
            bonus = {"wood": int(owned_capped) * 1, "clay": int(owned_capped) * 1, "iron": int(owned_capped) * 1, "food": int(owned_capped) * 2}
            self._send_json(200, {
                "schema": "territory_summary_v1",
                "player_id": player_id,
                "owned_tiles": int(owned),
                "owned_tiles_capped": int(owned_capped),
                "cap": int(cap),
                "bonus_per_tick": bonus,
            })
            return

        # C8.1 R8: read-only defense decision projection (retaliation queue + real economy).
        from clients.game_api.defense_route import handle_defense_get as _handle_defense_get
        if _handle_defense_get(self, path, u.query):
            return

        if path == "/api/game/threat":
            q = parse_qs(u.query)
            player_id = str((q.get("player_id") or [""])[0]).strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return

            # Deterministic threat summary: derived from world.threat.by_player (updated by tick_runner).
            try:
                w = self._load_world()
                threat = (w.get("threat") or {}) if isinstance(w, dict) else {}
                by_player = (threat.get("by_player") or {}) if isinstance(threat, dict) else {}
                if not isinstance(by_player, dict):
                    by_player = {}
                raw = int(by_player.get(str(player_id)) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                raw = 0

            if raw < 0:
                raw = 0
            if raw > 999:
                raw = 999

            # Threat levels are UX-only labels; numeric is the SSOT.
            if raw >= 120:
                level = "DANGER"
            elif raw >= 60:
                level = "WARY"
            else:
                level = "CALM"


            # V218: Next raid ETA (ticks) derived from truth: threat + owned tiles growth.
            owned_tiles = 0
            try:
                w2 = self._load_world()
                territory = (w2.get("territory") or {}) if isinstance(w2, dict) else {}
                owners = (territory.get("owners") or {}) if isinstance(territory, dict) else {}
                if isinstance(owners, dict):
                    for k in owners.keys():
                        try:
                            if str(owners.get(k) or "") == player_id:
                                owned_tiles += 1
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                            continue
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                owned_tiles = 0
            growth = owned_tiles
            if growth < 0:
                growth = 0
            if growth > 20:
                growth = 20
            # Define 'raid threshold' as DANGER boundary for now.
            raid_threshold = 120
            eta = 9999
            if int(raw) >= int(raid_threshold):
                eta = 0
            else:
                need = int(raid_threshold) - int(raw)
                if growth > 0:
                    # ceil(need/growth) without floats
                    eta = int((need + growth - 1) // growth)
                else:
                    eta = 9999
            threat_100 = int(raw) if int(raw) <= 100 else 100

            # C7.2 (#8): authoritative scheduled retaliation read from the EVENT QUEUE via the single
            # shared projection helper (load_pending derives pending from events.jsonl minus resolved
            # ids; the world.retaliation.pending map is only a validated mirror). A stale mirror with no
            # queue event yields scheduled=false; a real queued event yields a non-9999 ETA.
            scheduled = False
            retaliation_id = None
            arrive_tick = None
            cooldown_until = 0
            try:
                from game.mvp.threat_retaliation_v1 import load_pending as _rt_load
                _cur_tick = int(self._current_tick())
                _auth = _rt_load(self._get_workdir(), w if isinstance(w, dict) else {}, _cur_tick, reconcile=False)
                _p = _auth.get(str(player_id)) if isinstance(_auth, dict) else None
                _rt = (w.get("retaliation") or {}) if isinstance(w, dict) else {}
                cooldown_until = int((_rt.get("cooldown_until") or {}).get(str(player_id)) or 0) if isinstance(_rt, dict) else 0
                if isinstance(_p, dict) and int(_p.get("arrive_tick") or 0) > _cur_tick:
                    scheduled = True
                    retaliation_id = str(_p.get("retaliation_id") or "")
                    arrive_tick = int(_p.get("arrive_tick") or 0)
                    eta = max(0, arrive_tick - _cur_tick)
            except (ImportError, OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                pass

            self._send_json(200, {
                "schema": "threat_summary_v1",
                "player_id": player_id,
                "threat": int(raw),
                "threat_100": int(threat_100),
                "next_raid_eta_ticks": int(eta),
                "level": str(level),
                "thresholds": {"wary": 60, "danger": 120},
                "mitigation": {"npc_win_reduces": True, "hint": "Win NPC fights to reduce threat."},
                "scheduled": bool(scheduled),
                "retaliation_id": retaliation_id,
                "arrive_tick": arrive_tick,
                "cooldown_until": int(cooldown_until),
            })
            return


        if path == "/api/game/metrics":
            # Compact, player-facing metrics snapshot (safe to expose).
            wd = Path(self._get_workdir())
            out = {"schema": "metrics_v1", "ok": True}
            try:
                w = self._load_world()
                out["tick"] = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
            except (OSError, ValueError, TypeError, KeyError):
                out["tick"] = 0
            try:
                # If present, expose stats that the game already tracks.
                stats = self._load_json("world_stats.json", {"schema": "world_stats_v0"})
                if isinstance(stats, dict):
                    out["world_stats"] = stats
            except (OSError, ValueError, TypeError, KeyError):
                out["world_stats"] = {"schema": "world_stats_v0"}
            self._send_json(200, out)
            return
        if path == "/api/dao/proposals":
            from clients.game_api.dao_route import handle_dao_get as _hdg
            if _hdg(self, path):
                return

        if path == "/api/game/spawn/options":
            q = parse_qs(u.query)
            _ = str((q.get("player_id") or [""])[0]).strip() or "guest"
            # Suggest 3 deterministic tiles without committing state (peek).
            wd = self._get_workdir()
            picks = _beta_peek_spawn(wd, count=3)
            reasons = ["balanced_cluster_A", "balanced_cluster_B", "balanced_cluster_C"]
            options = []
            for idx, (sx, sy) in enumerate(picks):
                options.append({
                    "id": f"opt_{idx+1}",
                    "x": int(sx) if sx is not None else 0,
                    "y": int(sy) if sy is not None else 0,
                    "reason": reasons[idx] if idx < len(reasons) else "balanced",
                })
            self._send_json(200, {"ok": True, "options": options})

            return


        if path == "/api/health":


            # Legacy (smoke tests + simple probes): exact {"status":"ok"}


            # Belief/contract format: pass ?v=1 (or ?schema=health_v1)


            q = parse_qs(u.query or "")


            v = str((q.get("v") or [""])[0] or "").strip()


            schema = str((q.get("schema") or [""])[0] or "").strip()


            if v in ("1","true","yes","on") or schema == "health_v1":


                self._send_json(200, {"schema": "health_v1", "ok": True, "service": "game_api", "public_mode": self._is_public_mode(), "open_beta_mode": self._is_open_beta_mode(), "ops_key_configured": bool(str(os.environ.get("AURION_OPS_API_KEY"," ")).strip())})


                return


            self._send_json(200, {"status": "ok"})


            return

        

        # Ops: human-readable snapshot for debugging/monitoring (does not mutate state)
        if path == "/api/game/ops/summary":
            """Human-readable ops summary.

            Merges:
              - game scoreboard (workdir/ops/scoreboard_v1.json)
              - supervisor status (work_root/.aurion/status/stack_status.json) if present

            Adds stable "human feedback loop" metrics (created/no_progress/stop_reason/budgets).
            """
            from aurion.ops.scoreboard_v1 import load_scoreboard

            wd = Path(self._get_workdir())

            # 1) Scoreboard from the game workdir
            scoreboard = load_scoreboard(wd)

            # 2) Supervisor status (if we can locate the work_root)
            work_root = None
            env_root = (os.environ.get("AURION_DATA_DIR") or "").strip()
            if env_root:
                pr = Path(env_root)
                if pr.exists():
                    work_root = pr
            if work_root is None:
                # common layout: <work_root>/<game_workdir>
                work_root = wd.parent

            # Supervisor status discovery (Windows + prod layouts):
            # - <work_root>/.aurion/status/stack_status.json
            # - <work_root>/_aurion_work_root/.aurion/status/stack_status.json
            # - walk up from wd and check for sibling _aurion_work_root
            candidates = []
            try:
                candidates.append(work_root / ".aurion" / "status" / "stack_status.json")
                candidates.append(work_root / "_aurion_work_root" / ".aurion" / "status" / "stack_status.json")
                cur = wd
                for _ in range(4):
                    parent = cur.parent
                    if parent == cur:
                        break
                    candidates.append(parent / "_aurion_work_root" / ".aurion" / "status" / "stack_status.json")
                    cur = parent
            except (OSError, ValueError, TypeError):
                candidates = [work_root / ".aurion" / "status" / "stack_status.json"]

            sup_path = None
            for c in candidates:
                try:
                    if c.exists() and c.is_file():
                        sup_path = c
                        break
                except (OSError, ValueError, TypeError):
                    continue

            supervisor = {"present": False}
            if sup_path is not None:
                try:
                    supervisor = json.loads(sup_path.read_text(encoding="utf-8"))
                    supervisor["present"] = True
                    # Determinism + portability: do not leak absolute paths into ops output.
                    # Keep a stable relative hint when the file is inside a recognized layout.
                    rel_hint = None
                    try:
                        # Typical: <work_root>/.aurion/status/stack_status.json
                        rel_hint = str(sup_path.relative_to(work_root)).replace("\\", "/")
                    except (ValueError, TypeError):
                        rel_hint = None
                    supervisor["status_path"] = rel_hint or ".aurion/status/stack_status.json"
                except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                    supervisor = {"present": False, "error": "unreadable_status_json"}

            def _delta_dict(cur: Any, prev: Any) -> Optional[Dict[str, int]]:
                if not isinstance(cur, dict) or not isinstance(prev, dict):
                    return None
                out: Dict[str, int] = {}
                keys = sorted(set(list(cur.keys()) + list(prev.keys())))
                for k in keys:
                    try:
                        out[str(k)] = int(cur.get(k) or 0) - int(prev.get(k) or 0)
                    except (TypeError, ValueError):
                        out[str(k)] = 0
                return out

            # Per-cycle deltas (best-effort): counts + budgets + oracle
            counts_delta = None
            budgets_delta = None
            oracle_delta = None
            try:
                counts_delta = _delta_dict(supervisor.get("counts"), supervisor.get("prev_counts"))
                budgets_delta = _delta_dict(supervisor.get("budgets"), supervisor.get("prev_budgets"))
                oracle_delta = _delta_dict(supervisor.get("oracle_calls"), supervisor.get("prev_oracle"))
            except (TypeError, ValueError, KeyError):
                # Never fail the endpoint for missing/legacy keys.
                counts_delta = None
                budgets_delta = None
                oracle_delta = None

            # Budget consumption + belief-grade stop explanation.
            # All fields are best-effort and must remain deterministic.
            budget_limits = supervisor.get("budget_limits") if isinstance(supervisor, dict) else None
            budgets_now = supervisor.get("budgets") if isinstance(supervisor, dict) else None
            oracle_now = supervisor.get("oracle_calls") if isinstance(supervisor, dict) else None

            def _int_or0(v):
                try:
                    return int(v)
                except (TypeError, ValueError):
                    return 0

            def _budget_consumption() -> dict:
                limits = budget_limits if isinstance(budget_limits, dict) else {}
                b = budgets_now if isinstance(budgets_now, dict) else {}
                o = oracle_now if isinstance(oracle_now, dict) else {}

                # Map each limit -> used counter (when available).
                used_map = {
                    "max_oracle_calls_total": _int_or0(b.get("oracle_calls_total")),
                    "max_oracle_timeouts_total": _int_or0(o.get("timeouts_total")),
                    "max_failed_items_per_cycle": _int_or0(b.get("failed_items_this_cycle")),
                    "max_consecutive_no_progress_cycles": _int_or0(b.get("consecutive_no_progress_cycles")),
                    "budget_oracle_calls_per_cycle": _int_or0(b.get("oracle_calls_this_cycle")),
                }

                out = {}
                # Only include keys we know how to interpret. Keep order stable.
                for k in (
                    "max_oracle_calls_total",
                    "max_oracle_timeouts_total",
                    "max_failed_items_per_cycle",
                    "max_consecutive_no_progress_cycles",
                    "budget_oracle_calls_per_cycle",
                ):
                    lim = _int_or0(limits.get(k))
                    used = _int_or0(used_map.get(k))
                    item = {"used": used, "limit": lim}
                    if lim > 0:
                        item["remaining"] = max(0, lim - used)
                    out[k] = item
                return out

            budget_consumption = _budget_consumption()

            # Belief-grade stop explanation: a single unambiguous sentence + numbers (when available).
            stop_reason = None
            if isinstance(supervisor, dict):
                stop_reason = supervisor.get("stop_reason")

            stop_reason_s = str(stop_reason or "")

            def _fmt_budget_line(key: str, label: str) -> str:
                c = budget_consumption.get(key) if isinstance(budget_consumption, dict) else None
                if not isinstance(c, dict):
                    return label
                used = _int_or0(c.get("used"))
                lim = _int_or0(c.get("limit"))
                if lim > 0:
                    return f"{label} (used {used} / limit {lim})."
                return f"{label} (used {used})."

            stop_explain = ""
            # Normalize supervisor stop_reason across versions.
            # Older versions used keys like "max_oracle_calls_total".
            # Current supervisor uses explicit budget stop codes.
            norm = stop_reason_s
            if stop_reason_s == "BUDGET_ORACLE_CALLS_TOTAL_EXCEEDED":
                norm = "max_oracle_calls_total"
            elif stop_reason_s == "BUDGET_FAILED_ITEMS_PER_CYCLE_EXCEEDED":
                norm = "max_failed_items_per_cycle"
            elif stop_reason_s == "BUDGET_CONSECUTIVE_NO_PROGRESS_CYCLES_EXCEEDED":
                norm = "max_consecutive_no_progress_cycles"
            elif stop_reason_s == "ORACLE_TIMEOUT_BUDGET":
                norm = "max_oracle_timeouts_total"

            stop_explain = ""
            if norm == "":
                stop_explain = "Running (no stop_reason reported)."
            elif norm == "max_rounds_completed":
                cyc = _int_or0(supervisor.get("cycle")) if isinstance(supervisor, dict) else 0
                stop_explain = f"Stopped because max rounds budget was reached (max_rounds_completed). cycle={cyc}."
            elif norm == "max_oracle_calls_total":
                stop_explain = _fmt_budget_line("max_oracle_calls_total", "Stopped because total oracle call budget was reached (max_oracle_calls_total)")
            elif norm == "max_oracle_timeouts_total":
                stop_explain = _fmt_budget_line("max_oracle_timeouts_total", "Stopped because oracle timeout budget was reached (max_oracle_timeouts_total)")
            elif norm == "max_failed_items_per_cycle":
                stop_explain = _fmt_budget_line("max_failed_items_per_cycle", "Stopped because too many items failed in a single cycle (max_failed_items_per_cycle)")
            elif norm == "max_consecutive_no_progress_cycles":
                stop_explain = _fmt_budget_line("max_consecutive_no_progress_cycles", "Stopped because no-progress persisted for too many cycles (max_consecutive_no_progress_cycles)")
            elif norm == "ARCHIVE_ERROR_DETECTED":
                stop_explain = "Stopped because an archive error was detected (ARCHIVE_ERROR_DETECTED)."
            elif norm == "PRODUCT_STALL":
                stop_explain = "Stopped because product output stalled (PRODUCT_STALL)."
            else:
                stop_explain = f"Stopped: {stop_reason_s}"

            # Stable, human-friendly metrics (never break dashboards)
            # One-pager for humans (portal): headline + 3-5 bullets. Deterministic and backward-friendly.
            # NOTE: Keep short, avoid absolute paths, never raise.
            one_pager = {"headline": "", "bullets": []}
            try:
                head = "RUNNING"
                if stop_reason_s:
                    head = "STOP: " + stop_reason_s
                one_pager["headline"] = head

                bullets = []
                # 1) What is happening now (counts + deltas)
                c_now = supervisor.get("counts") if isinstance(supervisor, dict) else None
                if isinstance(c_now, dict):
                    bullets.append(
                        "queue: done={d} failed={f} no_progress={n}".format(
                            d=int(c_now.get("done") or 0),
                            f=int(c_now.get("failed") or 0),
                            n=int(c_now.get("no_progress") or 0),
                        )
                    )
                if isinstance(counts_delta, dict):
                    dd = int(counts_delta.get("done") or 0)
                    fd = int(counts_delta.get("failed") or 0)
                    nd = int(counts_delta.get("no_progress") or 0)
                    bullets.append(f"Δ per cycle: done={dd} failed={fd} no_progress={nd}")

                # 2) Budgets (only the most relevant)
                if isinstance(budget_consumption, dict):
                    parts = []
                    for k in (
                        "max_oracle_calls_total",
                        "max_oracle_timeouts_total",
                        "max_failed_items_per_cycle",
                        "max_consecutive_no_progress_cycles",
                    ):
                        item = budget_consumption.get(k)
                        if isinstance(item, dict):
                            lim = _int_or0(item.get("limit"))
                            used = _int_or0(item.get("used"))
                            if lim > 0:
                                parts.append(f"{k} {used}/{lim}")
                    if parts:
                        bullets.append("budgets: " + ", ".join(parts))

                # 3) Stop explanation (single line)
                if stop_explain:
                    bullets.append(stop_explain)

                # cap bullets deterministically
                one_pager["bullets"] = bullets[:5]
            except (TypeError, ValueError, KeyError):
                one_pager = None

            human = {
                "stop_reason": supervisor.get("stop_reason") if isinstance(supervisor, dict) else None,
                "stop_explain": stop_explain,
                "one_pager": one_pager,
                "counts": supervisor.get("counts") if isinstance(supervisor, dict) else None,
                "counts_delta": counts_delta,
                "budgets": supervisor.get("budgets") if isinstance(supervisor, dict) else None,
                "budget_limits": supervisor.get("budget_limits") if isinstance(supervisor, dict) else None,
                "budget_consumption": budget_consumption,
                "budgets_delta": budgets_delta,
                "oracle_calls": supervisor.get("oracle_calls") if isinstance(supervisor, dict) else None,
                "oracle_calls_delta": oracle_delta,
                "oracle_calls_total": supervisor.get("oracle_calls_total") if isinstance(supervisor, dict) else None,
                "oracle_calls_this_cycle": supervisor.get("oracle_calls_this_cycle") if isinstance(supervisor, dict) else None,
                "oracle_timeouts_total": supervisor.get("oracle_timeouts_total") if isinstance(supervisor, dict) else None,
                "oracle_timeouts_this_cycle": supervisor.get("oracle_timeouts_this_cycle") if isinstance(supervisor, dict) else None,
                "created": supervisor.get("created") if isinstance(supervisor, dict) else None,
                "no_progress": supervisor.get("no_progress") if isinstance(supervisor, dict) else None,
                "oracle_errors": supervisor.get("oracle_errors") if isinstance(supervisor, dict) else None,
                "policy_rejects": supervisor.get("policy_rejects") if isinstance(supervisor, dict) else None,
                "rounds_completed": supervisor.get("cycle") if isinstance(supervisor, dict) else None,
            }

            # Economy / stats snapshot (read-only). We surface only a small,
            # stable subset so dashboards stay deterministic across versions.
            world_stats = None
            try:
                wpath = wd / "world.json"
                if wpath.exists() and wpath.is_file():
                    wobj = json.loads(wpath.read_text(encoding="utf-8"))
                    if isinstance(wobj, dict):
                        st = wobj.get("stats")
                        world_stats = st if isinstance(st, dict) else None
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                world_stats = None

            economy = None
            if isinstance(world_stats, dict):
                # Key economy counters are optional; keep them grouped.
                economy = {
                    "keys": {
                        "minted_total": world_stats.get("keys_minted_total"),
                        "spent_total": world_stats.get("keys_spent_total"),
                        "traded_total": world_stats.get("keys_traded_total"),
                    }
                }

            # DAO summary (read-only) for ops/humans.
            dao = None
            try:
                from game.mvp.dao_engine_v1 import load_dao_state, list_proposals

                dstate = load_dao_state(workdir=wd)
                props = list_proposals(workdir=wd)
                total = len(props) if isinstance(props, list) else 0
                open_total = 0
                last_created_tick = None
                if isinstance(props, list):
                    for p in props:
                        if not isinstance(p, dict):
                            continue
                        if (p.get("status") or "").lower() in ("open", "active", "voting"):
                            open_total += 1
                        ct = p.get("created_tick")
                        if isinstance(ct, int):
                            if last_created_tick is None or ct > last_created_tick:
                                last_created_tick = ct
                dao = {
                    "present": isinstance(dstate, dict),
                    "proposals_total": total,
                    "open_total": open_total,
                    "last_created_tick": last_created_tick,
                }
            except (ImportError, OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, KeyError):
                # DAO is optional; never break ops summary.
                dao = None

            # Patches (DAO release artifacts) — deterministic directory scan
            patches_dir = wd / 'patches'
            patch_files = []
            try:
                if patches_dir.exists() and patches_dir.is_dir():
                    patch_files = sorted([pp for pp in patches_dir.glob('*.json') if pp.is_file()], key=lambda pp: pp.as_posix())
            except (OSError, ValueError, TypeError):
                patch_files = []

            latest_patch = None
            if patch_files:
                lp = patch_files[-1]
                try:
                    obj = json.loads(lp.read_text(encoding='utf-8'))
                    if isinstance(obj, dict):
                        latest_patch = {
                            'file': str(lp.name),
                            'patch_id': str(obj.get('patch_id') or ''),
                            'proposal_id': str(obj.get('proposal_id') or ''),
                            'apply_tick': obj.get('apply_tick'),
                        }
                    else:
                        latest_patch = {'file': str(lp.name), 'patch_id': '', 'proposal_id': '', 'apply_tick': None}
                except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                    latest_patch = {'file': str(lp.name), 'patch_id': '', 'proposal_id': '', 'apply_tick': None}

            patches = {
                'dir': 'patches/',
                'count': int(len(patch_files)),
                'latest': latest_patch,
            }

            # Studio health (best-effort): server-side local call to avoid CORS/auth confusion in the browser.
            studio_health = {"present": False, "ok": False, "status": "unknown", "schema": "studio_health_v1"}
            try:
                import http.client

                conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=0.6)
                conn.request("GET", "/api/health")
                resp = conn.getresponse()
                data = resp.read()
                conn.close()
                if int(resp.status) == 200:
                    try:
                        obj = json.loads(data.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                        obj = {}
                    if isinstance(obj, dict):
                        studio_health = {
                            "present": True,
                            "ok": str(obj.get("status") or "") == "ok",
                            "status": str(obj.get("status") or ""),
                            "service": str(obj.get("service") or ""),
                            "schema": str(obj.get("schema") or "studio_health_v1"),
                        }
                    else:
                        studio_health = {"present": True, "ok": False, "status": "invalid_json", "schema": "studio_health_v1"}
                else:
                    studio_health = {"present": True, "ok": False, "status": f"http_{int(resp.status)}", "schema": "studio_health_v1"}
            except (OSError, ValueError, TypeError):
                studio_health = {"present": False, "ok": False, "status": "unreachable", "schema": "studio_health_v1"}

            # Normalized governance summary (stable field names for UI).
            governance = {"present": False, "total": 0, "open": 0, "latest": []}
            if isinstance(dao, dict):
                governance["present"] = bool(dao.get("present"))
                governance["total"] = int(dao.get("proposals_total") or 0)
                governance["open"] = int(dao.get("open_total") or 0)
                governance["latest"] = []
                try:
                    from game.mvp.dao.dao_state import list_proposals

                    props2 = list_proposals(workdir=wd)
                    open_ids = []
                    if isinstance(props2, list):
                        for p in props2:
                            if not isinstance(p, dict):
                                continue
                            st = str(p.get("status") or "").lower()
                            if st in ("open", "active", "voting"):
                                pid = str(p.get("proposal_id") or p.get("id") or "").strip()
                                if pid:
                                    open_ids.append(pid)
                    governance["latest"] = sorted(set(open_ids))[:10]
                except (ImportError, OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, KeyError):
                    governance["latest"] = []

            # Compact supervisor view: keep only the most useful keys
            supervisor_compact = None
            if isinstance(supervisor, dict) and supervisor.get("present"):
                keep = {
                    "present": True,
                    "status_path": supervisor.get("status_path") or ".aurion/status/stack_status.json",
                    "cycle": supervisor.get("cycle"),
                    "stop_reason": supervisor.get("stop_reason"),
                    "stop_explain": stop_explain or "",
                    "counts": supervisor.get("counts"),
                    "delta_counts": counts_delta,
                    "budgets": supervisor.get("budgets"),
                    "delta_budgets": budgets_delta,
                    "max_rounds_completed": supervisor.get("max_rounds_completed"),
                    "oracle_calls": supervisor.get("oracle_calls"),
                    "delta_oracle_calls": oracle_delta,
                    "oracle_errors": supervisor.get("oracle_errors"),
                    "policy_rejects": supervisor.get("policy_rejects"),
                    "created": supervisor.get("created"),
                    "no_progress": supervisor.get("no_progress"),
                    "last_cycle": supervisor.get("last_cycle"),
                }
                supervisor_compact = keep
            else:
                supervisor_compact = supervisor

            self._send_json(200, {
                "ok": True,
                "schema": "ops_summary_v2",
                "workdir": str(wd),
                "work_root": str(work_root) if work_root else None,
                "scoreboard": scoreboard,
                "supervisor": supervisor_compact,
                "human": human,
                "counts_delta": counts_delta,
                "budgets_delta": budgets_delta,
                "oracle_calls_delta": oracle_delta,
                "world_stats": world_stats,
                "economy": economy,
                "dao": dao,
                "governance": governance,
                "patches": patches,
                "studio_health": studio_health,
            })
            return
        if path == "/api/game/sessions":
            reg = _load_sessions_registry()
            items = reg.get("items") if isinstance(reg, dict) else []
            out_items = []
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    out_items.append({
                        "session_id": str(it.get("session_id") or ""),
                        "workdir": str(it.get("workdir") or ""),
                    })
            out_items.sort(key=lambda x: x.get("session_id") or "")
            self._send_json(200, {"schema": "sessions_v0", "items": out_items})
            return

        # P52: season as product


        if path == "/api/game/alliances":
            q = parse_qs(u.query)
            player_id = str((q.get("player_id") or [""])[0]).strip()
            if not player_id:
                # best-effort: allow dev web without telegram
                player_id = ""
            wd = Path(self._get_workdir())
            doc = _load_json_file(wd / "alliances.json", {"schema":"alliances_v0","alliances":{},"member_of":{}})
            member_of = doc.get("member_of") if isinstance(doc, dict) else {}
            alliances = doc.get("alliances") if isinstance(doc, dict) else {}
            tag = str((member_of or {}).get(player_id) or "") if isinstance(member_of, dict) else ""
            out = {"schema":"alliances_v0","your_tag": tag or None, "alliance": None}
            if tag and isinstance(alliances, dict) and tag in alliances and isinstance(alliances.get(tag), dict):
                a = dict(alliances[tag])
                a["tag"] = tag
                # KROK 27: Build members_map from members_meta (real data, not constructed)
                mem = a.get("members") if isinstance(a.get("members"), list) else []
                members_meta = a.get("members_meta") if isinstance(a.get("members_meta"), dict) else {}
                roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
                members_map = {}
                for pid in sorted([str(x) for x in mem if str(x)]):
                    # KROK 27: Use members_meta if available, fallback to roles
                    meta = members_meta.get(pid) if isinstance(members_meta, dict) else {}
                    if isinstance(meta, dict) and meta.get("joined_tick") is not None:
                        members_map[pid] = {
                            "role": str(meta.get("role") or roles.get(pid) or "member"),
                            "joined_tick": int(meta.get("joined_tick") or 0)
                        }
                    else:
                        # Fallback for old data: use created_tick for creator, None for others
                        members_map[pid] = {
                            "role": str(roles.get(pid) or "member"),
                            "joined_tick": int(a.get("created_tick") or 0) if pid == a.get("created_by") else None
                        }
                a["members_map"] = members_map
                a["members"] = sorted([str(x) for x in mem if str(x)])
                a["members_count"] = len(a["members"])
                out["alliance"] = a
            self._send_json(200, out)
            return

        if path == "/api/game/market/offers" or path == "/api/game/market/locks":
            from clients.game_api.market_read_route import handle_market_get as _hmg
            if _hmg(self, path, parse_qs(u.query)):
                return

        from clients.game_api.market_api_route import handle_market_get_api as _hmga
        if _hmga(self, path, u):
            return

        if path == "/api/game/trade_journal/health":
            wd = Path(self._get_workdir())
            jp = wd / "trade_events.jsonl"
            req = {}
            commits = set()
            lines = []
            if jp.exists():
                try:
                    lines = jp.read_text(encoding="utf-8").splitlines()[-20000:]
                except (OSError, UnicodeDecodeError, ValueError):
                    lines = []
            for line in lines:
                if not line.strip():
                    continue
                try:
                    ev = json.loads(line)
                except (OSError, UnicodeDecodeError, ValueError):
                    continue
                if not isinstance(ev, dict):
                    continue
                t = str(ev.get("type") or "")
                tid = str(ev.get("trade_id") or "")
                if not tid:
                    continue
                if t == "TRADE_ACCEPT_REQUEST":
                    req[tid] = ev
                elif t == "TRADE_ACCEPT_COMMIT":
                    commits.add(tid)
            pending = [tid for tid in req.keys() if tid not in commits]
            pending.sort()
            self._send_json(200, {
                "schema": "trade_journal_health_v1",
                "requests": int(len(req)),
                "commits": int(len(commits)),
                "pending": int(len(pending)),
                "pending_ids": pending[-20:],
            })
            return

        if path == "/api/wallet/balance":
            q = parse_qs(u.query)
            player_id = str((q.get("player_id") or [""])[0]).strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            wd = self._get_workdir()
            bal = _project_wallet_balance(str(wd), player_id)
            self._send_json(200, {"ok": True, "player_id": player_id, "balance": bal})
            return



        if path == "/api/game/metrics/daily":
            # Read-only daily aggregates for observability (no DB).
            try:
                q = parse_qs(u.query or "")
                try:
                    limit = int((q.get("limit") or ["30"])[0] or 30)
                except (OSError, UnicodeDecodeError, ValueError):
                    limit = 30
                limit = max(1, min(120, int(limit)))
            except (OSError, UnicodeDecodeError, ValueError):
                limit = 30
            from game.mvp.metrics import update_metrics_from_activity
            m = update_metrics_from_activity(self._get_workdir())
            days = (m.get("days") or {}) if isinstance(m, dict) else {}
            items = []
            if isinstance(days, dict):
                for k, v in days.items():
                    if not isinstance(v, dict):
                        continue
                    it = dict(v)
                    it["day"] = int(it.get("day") or int(k) if str(k).lstrip("-").isdigit() else 0)
                    items.append(it)
            items.sort(key=lambda r: int(r.get("day") or 0), reverse=True)
            self._send_json(200, {"schema": "metrics_daily_v1", "day_len": int(m.get("day_len") or 1000) if isinstance(m, dict) else 1000, "items": items[:limit]})
            return
        if path == "/api/game/activity/health":
            wd = Path(self._get_workdir())
            ap = wd / "activity_events.jsonl"
            count = 0
            newest = None
            if ap.exists():
                try:
                    lines = ap.read_text(encoding="utf-8").splitlines()
                    count = len([x for x in lines if x.strip()])
                    for line in reversed(lines):
                        if not line.strip():
                            continue
                        try:
                            ev = json.loads(line)
                        except (OSError, UnicodeDecodeError, ValueError):
                            continue
                        if isinstance(ev, dict):
                            newest = {"type": ev.get("type"), "tick": int(ev.get("tick") or 0), "player_id": ev.get("player_id")}
                            break
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("activity_event_scan_failed", str(e))
                    pass
            self._send_json(200, {"schema": "activity_health_v1", "count": int(count), "newest": newest})
            return

        if path == "/api/game/season" or path == "/api/game/season/objectives":
            from clients.game_api.season_route import handle_season_get as _hsg
            if _hsg(self, path):
                return

        if path in ("/api/game/errors", "/api/game/errors/catalog"):
            # UI loads a local error catalog to show stable, human-readable reasons for rejects.
            # Never 404 here; missing or malformed catalog should not brick the UI.
            repo = _repo_root()
            p = repo / "game" / "errors.json"
            raw = None
            try:
                if p.exists():
                    raw = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, ValueError):
                raw = None

            items = []
            try:
                if isinstance(raw, dict) and isinstance(raw.get("items"), list):
                    items = [x for x in raw.get("items") if isinstance(x, dict)]
                elif isinstance(raw, dict):
                    # Legacy format: {code: "message", ...}
                    items = [{"code": str(k), "title": str(k), "message": str(v)} for k, v in raw.items()]
                elif isinstance(raw, list):
                    items = [x for x in raw if isinstance(x, dict)]
            except (OSError, UnicodeDecodeError, ValueError, TypeError):
                items = []

            # Normalize + deterministic order
            norm = []
            for it in items:
                code = str(it.get("code") or "")
                if not code:
                    continue
                title = str(it.get("title") or it.get("short") or code)
                msg = str(it.get("message") or it.get("detail") or "")
                norm.append({"code": code, "title": title, "message": msg})
            norm.sort(key=lambda r: r.get("code") or "")
            payload = {"schema": "errors_catalog_v0", "items": norm}
            self._send_json(200, payload)
            return


        if path == "/api/game/health":
            # Human-friendly health for ops + UI (P11).
            wd = self._get_workdir()
            w = {}
            try:
                wp = Path(wd) / "world.json"
                if wp.exists():
                    w = json.loads(wp.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, ValueError):
                w = {}
            tick = None
            try:
                tick = int((w.get("tick") if isinstance(w, dict) else None) or 0)
            except (OSError, UnicodeDecodeError, ValueError):
                tick = 0

            strict = str(os.environ.get("AURION_TICKER_STRICT") or "").strip() in ("1","true","TRUE","yes","YES","on","ON")

            # pending tmp hygiene
            pending_tmp = False
            try:
                pending_tmp = any(p.name.endswith(".tmp") for p in Path(wd).rglob("*.tmp"))
            except (OSError, UnicodeDecodeError, ValueError):
                pending_tmp = False

            # snapshots latest
            snap_last = None
            try:
                sdir = Path(wd) / "snapshots"
                if sdir.exists():
                    nums = []
                    for p in sdir.iterdir():
                        if p.is_dir() and p.name.startswith("tick_"):
                            try:
                                nums.append(int(p.name.split("_",1)[1]))
                            except (OSError, UnicodeDecodeError, ValueError) as e:
                                ops_warn("snapshot_seq_parse_failed", str(e))
                                pass
                    if nums:
                        snap_last = max(nums)
            except (OSError, UnicodeDecodeError, ValueError):
                snap_last = None

            # invariant failures (surface first/last)
            inv_last = None
            try:
                rdir = Path(wd) / "reports"
                if rdir.exists():
                    inv = sorted([p for p in rdir.glob("invariant_fail_*.json") if p.is_file()], key=lambda p: p.name)
                    if inv:
                        inv_last = inv[-1].name
            except (OSError, UnicodeDecodeError, ValueError):
                inv_last = None

            out = {
                "status": "ok",
                "workdir": str(wd),
                "tick": tick,
                "frozen": bool(w.get("frozen")) if isinstance(w, dict) else False,
                "freeze_reason": (w.get("freeze_reason") if isinstance(w, dict) else None),
                "freeze_tick": (w.get("freeze_tick") if isinstance(w, dict) else None),
                "season_id": ((w.get("season") or {}).get("season_id") if isinstance(w, dict) and isinstance(w.get("season"), dict) else None),
                "strict": bool(strict),
                "pending_tmp": bool(pending_tmp),
                "snapshot_last_tick": snap_last,
                "invariant_fail_last": inv_last,
                "ticker_status": self._load_json("ticker_status.json", {}),
            }

            # Best-effort link to latest season_end report, if present.
            try:
                rdir = Path(wd) / "reports"
                if rdir.exists():
                    cands = sorted([p for p in rdir.glob("season_end_*.json") if p.is_file()], key=lambda p: p.name)
                    if cands:
                        out["season_end_report"] = f"reports/{cands[-1].name}"
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("season_end_report_scan_failed", str(e))
                pass
            self._send_json(200, out)
            return

        if path == "/api/game/errors":
            # UI loads a local error catalog to show stable, human-readable reject reasons.
            # Never 404 here; missing catalog should not brick the UI.
            repo = _repo_root()
            catalog_path = repo / "game" / "errors.json"
            try:
                raw = catalog_path.read_text(encoding="utf-8")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    data = {"errors": []}
            except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
                data = {"errors": []}
            self._send_json(200, data)
            return

        if path == "/api/game/season_end_report":
            # Return latest season_end report JSON (best-effort, read-only).
            wd = self._get_workdir()
            rdir = Path(wd) / "reports"
            try:
                cands = sorted([p for p in rdir.glob("season_end_*.json") if p.is_file()], key=lambda p: p.name)
            except (OSError, UnicodeDecodeError, ValueError):
                cands = []
            if not cands:
                # UX: avoid noisy 404s in browser console when the report isn't produced yet.
                self._send_json(200, {"schema": "season_end_report_v1", "exists": False, "items": []})
                return
            p = cands[-1]
            try:
                obj = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, ValueError):
                self._send_json(500, {"error": "invalid_report_json"})
                return
            self._send_json(200, obj)
            return
        
        if path == "/api/game/season/end_state":
            # Return season end state (read-only).
            try:
                from game.mvp.season_end_v1 import compute_season_end_state
                wd = self._get_workdir()
                result = compute_season_end_state(str(wd))
                self._send_json(200, result)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                self._send_json(500, {"ok": False, "error": "season_end_state_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return
        
        if path == "/api/game/season/scores":
            # Return season scores (read-only).
            try:
                from game.mvp.season_end_v1 import compute_season_scores
                wd = self._get_workdir()
                result = compute_season_scores(str(wd))
                self._send_json(200, result)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "season_scores_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return
        
        if path == "/api/game/season/archive/list":
            # Return list of archived seasons (read-only).
            try:
                wd = self._get_workdir()
                archive_dir = Path(wd) / "ops" / "season_archive"
                archives = []
                if archive_dir.exists():
                    for season_dir in sorted(archive_dir.iterdir()):
                        if season_dir.is_dir() and season_dir.name.startswith("season_"):
                            season_id = season_dir.name.replace("season_", "")
                            freeze_path = season_dir / "FREEZE.json"
                            meta_path = season_dir / "meta.json"
                            if freeze_path.exists() and meta_path.exists():
                                try:
                                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                                    freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
                                    archives.append({
                                        "season_id": str(season_id),
                                        "tick": int(meta.get("tick") or 0),
                                        "freeze_hash": str(freeze.get("hash") or ""),
                                    })
                                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                                    ops_warn("season_archive_meta_parse_failed", str(e))
                                    pass
                self._send_json(200, {
                    "schema": "season_archive_list_v1",
                    "archives": sorted(archives, key=lambda a: int(a.get("tick") or 0), reverse=True),
                })
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                self._send_json(500, {"error": "season_archive_list_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return
        
        # KROK 52: Season rewards claim endpoint
        if path == "/api/game/season/claim":
            if self._reject_bad_origin_for_write():
                return
            body = self._read_json_body()
            player_id = str(body.get("player_id") or "").strip()
            client_request_id = _get_client_request_id_or_fail(body)
            
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            
            try:
                from game.mvp.season_v1 import apply_season_rewards, _load_season_state
                workdir = self._get_workdir()
                season_state = _load_season_state(workdir)
                season_id = str(season_state.get("season_id") or "S1")
                
                # Check if season has ended
                phase = str(season_state.get("phase") or "ACTIVE")
                if phase != "ENDED":
                    self._send_json(400, {"error": "season_not_ended", "phase": phase})
                    return
                
                # Apply rewards (idempotent by tx_id)
                result = apply_season_rewards(workdir)
                if result.get("ok"):
                    # Get player's reward
                    rewards = result.get("rewards", {})
                    player_reward = rewards.get(player_id, {})
                    self._send_json(200, {
                        "ok": True,
                        "season_id": season_id,
                        "reward": player_reward,
                        "already_claimed": bool(result.get("already_claimed", {}).get(player_id, False)),
                    })
                else:
                    self._send_json(400, result)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "season_claim_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return



        # Beta UX: one-click support bundle download
        if path == "/api/game/support_bundle":
            q = parse_qs(u.query or "")
            p0 = (q.get("player_id") or [""])[0]
            player_id = str(p0 or "").strip() or "guest"
            try:
                from tools.support_bundle import build_support_bundle

                workdir = self._resolve_workdir(u, player_id=player_id)
                rr = _repo_root()
                res = build_support_bundle(workdir=str(workdir), repo_root=str(rr), player_id=player_id)
                out_path = str(res.get("path") or "")
                zp = Path(out_path)
                if not zp.is_file():
                    self._send_json(500, {"error": "support_bundle_missing"})
                    return
                data = zp.read_bytes()
                self.send_response(200)
                self._send_cors_headers_if_needed()
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", "attachment; filename=aurion_support_bundle.zip")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "support_bundle_failed", "detail": str(e)})
            return
        if path == "/api/game/tick_summary":
            obj = self._load_json("latest_tick_summary.json", self._load_json("last_tick_summary.json", {"schema": "tick_summary_v1", "tick": 0, "items": []}))
            if not isinstance(obj, dict):
                obj = {"schema": "tick_summary_v1", "tick": 0, "items": []}
            self._send_json(200, obj)
            return

        if path == "/api/game/village_at":
            # KROK 140: Lightweight endpoint for single village at coordinates
            player_id = self._resolve_player_id(body)
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            q_all = parse_qs(u.query)
            try:
                x = int((q_all.get("x") or ["0"])[0])
                y = int((q_all.get("y") or ["0"])[0])
            except (OSError, UnicodeDecodeError, ValueError):
                self._send_json(400, {"error": "invalid_coords"})
                return
            workdir = self._get_workdir()

            # Ensure beta start works from a brand-new _aurion_work_root.
            # This endpoint is used by the portal launcher (7070/game) and must
            # be able to create a fresh deterministic world on demand.
            try:
                wd = Path(workdir)
                if not (wd / "truth" / "world.json").exists():
                    from game.mvp.tick_runner import init_workdir

                    init_workdir(workdir, seed=1, season_length_ticks=1000)
            except (OSError, RuntimeError, ValueError):
                # Fall through: the subsequent operations will return a readable
                # error response (instead of crashing the socket).
                pass
            villages_doc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
            occ_doc = self._load_json("occupied_tiles.json", {"schema": "occupied_tiles_v0", "occupied": {}})
            vmap = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
            occ_map = occ_doc.get("occupied") if isinstance(occ_doc.get("occupied"), dict) else {}
            key = f"{x},{y}"
            village_id = occ_map.get(key) if isinstance(occ_map, dict) else None
            if village_id and village_id in vmap:
                village = vmap[village_id]
                if isinstance(village, dict):
                    # KROK 146: Ensure village_id is in response (even if missing in dict)
                    village = dict(village)  # Make a copy
                    if "village_id" not in village:
                        village["village_id"] = village_id
                    self._send_json(200, {"schema": "village_at_v1", "village": village})
                    return
            self._send_json(404, {"error": "no_village_at_coords", "x": x, "y": y})
            return

        if path == "/api/game/villages":
            vdoc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
            items = []
            vs = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}
            if isinstance(vs, dict):
                for vid in sorted(vs.keys()):
                    v = vs.get(vid)
                    if not isinstance(v, dict):
                        continue
                    troops = v.get("troops") if isinstance(v.get("troops"), dict) else {}
                    buildings = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
                    power = 0
                    try:
                        power += sum(int(troops.get(k, 0) or 0) for k in troops.keys())
                    except (OSError, UnicodeDecodeError, ValueError):
                        power += 0
                    try:
                        power += sum(int(buildings.get(k, 0) or 0) for k in buildings.keys())
                    except (OSError, UnicodeDecodeError, ValueError):
                        power += 0
                    items.append({
                        "village_id": str(vid),
                        "owner_id": str(v.get("owner_id") or ""),
                        "x": v.get("x"),
                        "y": v.get("y"),
                        "power_score": int(power),
                        "last_seen_tick": int((self._load_world().get("tick") or 0) if isinstance(self._load_world(), dict) else 0),
                    })
            self._send_json(200, {"schema": "villages_list_v1", "items": items})
            return


        if path == "/api/game/world_map":
            q = q_all
            player_id = (q.get("player_id") or [""])[0]
            if not str(player_id or "").strip():
                # 1) session token (open_beta web)
                tok = str(self.headers.get("X-AURION-SESSION") or "").strip()
                if tok:
                    p = decode_session_token(tok, current_tick=self._current_tick())
                    if isinstance(p, dict) and str(p.get("player_id") or "").strip():
                        player_id = str(p.get("player_id") or "")
                # 2) telegram initData (mini app)
                if not str(player_id or "").strip():
                    try:
                        uid = self._get_verified_tg_user_id()
                    except ValueError:
                        uid = None
                    if uid is not None:
                        player_id = player_id_from_telegram_user(int(uid))
            try:
                radius = int((q.get("radius") or ["10"])[0])
            except (OSError, UnicodeDecodeError, ValueError):
                radius = 10
            radius = max(1, min(30, int(radius)))
            world = self._load_world()
            tick = int((world.get("tick") or 0) if isinstance(world, dict) else 0)
            seed = int((world.get("seed") or 1) if isinstance(world, dict) else 1)
            # locate center from player's first village (if any)
            villages_doc = self._load_json("villages.json", {"schema":"villages_v0","villages":{}})
            tiles_doc = self._load_json("tiles.json", {"schema":"tiles_v0","owners":{}})
            poi_state = self._load_json("poi_state.json", {"schema":"poi_state_v1","items":{}})
            npc_state = _load_npc_state(self._get_workdir())
            owners_map = (tiles_doc.get("owners") or {}) if isinstance(tiles_doc, dict) else {}
            if not isinstance(owners_map, dict):
                owners_map = {}
            vmap = (villages_doc.get("villages") or {}) if isinstance(villages_doc, dict) else {}
            cx, cy = 0, 0
            if player_id and isinstance(vmap, dict):
                owned = []
                for vid, vv in vmap.items():
                    if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id):
                        owned.append((str(vid), vv))
                owned.sort(key=lambda t: t[0])
                if owned:
                    vv = owned[0][1]
                    try:
                        cx, cy = int(vv.get("x") or 0), int(vv.get("y") or 0)
                    except (OSError, UnicodeDecodeError, ValueError):
                        cx, cy = 0, 0

            # P43: Fog of war (seen/scanned tiles) + WORLD v1 intel sharing (optional)
            players_doc = self._load_json("players.json", {"schema":"players_v0","players":{}})
            alliances_doc = self._load_json("alliances.json", {"schema":"alliances_v0","alliances":{}})
            try:
                from game.mvp.world_config import load_world_config
                from game.mvp.intel_sharing import compute_visible_sets
                cfg = load_world_config(self._get_workdir())
                seen_set, scanned_set = compute_visible_sets(
                    player_id=str(player_id),
                    players_doc=players_doc if isinstance(players_doc, dict) else None,
                    alliances_doc=alliances_doc if isinstance(alliances_doc, dict) else None,
                    world_config=cfg if isinstance(cfg, dict) else None,
                )
            except (OSError, UnicodeDecodeError, ValueError, TypeError):
                seen_set = set()
                scanned_set = set()
            # If player has no seen tiles (fresh), only reveal the center village tile.
            # Scanning is the intended discovery mechanic (P47).
            if player_id and not seen_set:
                seen_set.add(f"{int(cx)},{int(cy)}")

            # window tiles
            tiles = []
            # quick index for village markers
            v_by_xy: Dict[Tuple[int,int], Dict[str, Any]] = {}
            if isinstance(vmap, dict):
                for vid, vv in vmap.items():
                    if not isinstance(vv, dict):
                        continue
                    try:
                        x, y = int(vv.get("x") or 0), int(vv.get("y") or 0)
                    except (OSError, UnicodeDecodeError, ValueError):
                        continue
                    owner = str(vv.get("owner_id") or "")
                    marker = {"village_id": str(vid), "owner_id": owner}
                    if owner.startswith("npc_"):
                        tier = _npc_tier_from_owner(owner)
                        camps = (npc_state.get("camps") or {}) if isinstance(npc_state, dict) else {}
                        cst = camps.get(str(vid)) if isinstance(camps, dict) else None
                        cd = int((cst or {}).get("cooldown_until_tick") or 0) if isinstance(cst, dict) else 0
                        marker["npc"] = {"tier": int(tier), "difficulty": _npc_expected_difficulty(tier), "cooldown_until_tick": int(cd), "ready": bool(cd <= tick)}
                    v_by_xy[(x,y)] = marker

            for dy in range(-radius, radius+1):
                row = []
                for dx in range(-radius, radius+1):
                    x = int(cx) + int(dx)
                    y = int(cy) + int(dy)
                    ok = f"{x},{y}"
                    if player_id and seen_set and ok not in seen_set:
                        # P34.3: Fog of war — hide tile details, but keep distant village marker.
                        marker = v_by_xy.get((x, y))
                        if marker:
                            row.append({"x": int(x), "y": int(y), "unknown": True, "village": marker, "occupied_by": "village"})
                        else:
                            row.append({"x": int(x), "y": int(y), "unknown": True})
                        continue
                    t = self._get_tile_world_aware(x, y, seed)
                    # P53: seen-but-not-scanned tiles should not leak POI tier/key/cooldown.
                    if player_id and ok in seen_set and ok not in scanned_set:
                        try:
                            if isinstance(t, dict) and isinstance(t.get("poi"), dict):
                                if str(t["poi"].get("type") or "") == "dungeon":
                                    t["poi"] = {"type": "dungeon"}
                        except (OSError, UnicodeDecodeError, ValueError) as e:
                            ops_warn("map_poi_dungeon_parse_failed", str(e))
                            pass
                    # P40.2: attach POI cooldown info (only for scanned tiles; P53 no-leak)
                    try:
                        if (
                            player_id
                            and ok in scanned_set
                            and isinstance(t, dict)
                            and isinstance(t.get('poi'), dict)
                            and str(t['poi'].get('type') or '') == 'dungeon'
                        ):
                            ps_items = poi_state.get('items') if isinstance(poi_state, dict) else {}
                            st = ps_items.get(ok) if isinstance(ps_items, dict) else None
                            if isinstance(st, dict):
                                cd = int(st.get('cooldown_until_tick') or 0)
                                if cd > 0:
                                    t['poi'] = {**t['poi'], 'cooldown_until_tick': cd, 'cooldown_active': (cd > tick)}
                    except (OSError, UnicodeDecodeError, ValueError) as e:
                        ops_warn("map_poi_cooldown_parse_failed", str(e))
                        pass
                    if ok in owners_map:
                        t = {**t, "owner_id": str(owners_map.get(ok) or ""), "claimed": True}
                    marker = v_by_xy.get((x,y))
                    if marker:
                        # NPC camps: attach tier + cooldown state for farm loop.
                        try:
                            oid = str(marker.get("owner_id") or "")
                            if oid.startswith("npc_"):
                                camp = (npc_state.get("camps") or {}).get(str(marker.get("village_id") or "")) if isinstance(npc_state, dict) else None
                                tier = _npc_tier_from_owner(oid)
                                cd = int((camp or {}).get("cooldown_until_tick") or 0) if isinstance(camp, dict) else 0
                                marker = {**marker, "npc": {"tier": int(tier), "difficulty": _npc_expected_difficulty(int(tier)), "cooldown_until_tick": int(cd), "ready": bool(int(cd) <= int(tick))}}
                        except (OSError, UnicodeDecodeError, ValueError) as e:
                            ops_warn("map_npc_marker_parse_failed", str(e))
                            pass
                        # KROK 31: Add alliance_tag to village marker if owner is in alliance
                        try:
                            from game.mvp.alliances import get_member_tag
                            vid = str(marker.get("village_id") or "")
                            owner_id = str(marker.get("owner_id") or "")
                            if owner_id and not owner_id.startswith("npc_"):
                                workdir = self._get_workdir()
                                tag = get_member_tag(str(workdir), owner_id)
                                if tag:
                                    marker["alliance_tag"] = tag
                        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                            ops_warn("map_alliance_tag_parse_failed", str(e))
                            pass
                        t = {**t, "village": marker, "occupied_by": "village"}
                    row.append(t)
                tiles.append(row)

            out = {
                "schema":"world_map_v0",
                "seed": seed,
                "tick": tick,
                "center": {"x": int(cx), "y": int(cy)},
                "radius": int(radius),
                "tiles": tiles,
            }
            self._send_json(200, out)
            return

        if path == "/api/game/catalog":
            # Minimal catalog for UI (P15): buildings/units costs and world params.
            world = self._load_world()
            params = (world.get("params") or {}) if isinstance(world, dict) else {}
            # Factions catalog (P50.3): bonuses displayed during registration.
            try:
                repo_root = Path(__file__).resolve().parents[2]
                factions_path = repo_root / "game" / "config" / "factions_v1.json"
                factions_doc = json.loads(factions_path.read_text(encoding="utf-8")) if factions_path.exists() else {}
            except (OSError, UnicodeDecodeError, ValueError):
                factions_doc = {}
            buildings = []
            for b in ("farm", "hq", "barracks", "warehouse", "wall", "lumberyard", "clay_pit", "iron_mine", "crop_field", "workshop"):
                levels = []
                for lvl in range(1, 6):
                    levels.append({
                        "level": lvl,
                        "cost": _build_cost_static(b, lvl),
                        "duration_ticks": int(build_duration_ticks(lvl)),
                    })
                buildings.append({"building": b, "levels": levels})
            units = [
                {"unit": "militia", "train_duration_ticks": 2, "cost": {"wood": 0, "clay": 0, "iron": 0, "food": 0}},
                {"unit": "archer", "train_duration_ticks": 3, "cost": {"wood": 2, "clay": 1, "iron": 1, "food": 1}},
            ]
            self._send_json(200, {
                "schema": "catalog_v1",
                "params": {
                    "resource_rate_per_tick": params.get("resource_rate_per_tick"),
                    "resource_cap": params.get("resource_cap"),
                    "travel_time_ticks": params.get("travel_time_ticks"),
                },
                "factions": (factions_doc.get("factions") or {}) if isinstance(factions_doc, dict) else {},
                "buildings": buildings,
                "units": units,
            })
            return

        if path == "/api/game/crafting":
            # Crafting catalog (blueprint recipes) for Forge UI.
            try:
                repo_root = Path(__file__).resolve().parents[2]
                recipes_path = repo_root / "game" / "content" / "crafting" / "recipes_v1.json"
                recipes_doc = json.loads(recipes_path.read_text(encoding="utf-8")) if recipes_path.exists() else {}
            except (OSError, UnicodeDecodeError, ValueError):
                recipes_doc = {}
            recipes = (recipes_doc.get("recipes") or {}) if isinstance(recipes_doc, dict) else {}
            self._send_json(200, {"schema": "crafting_catalog_v1", "recipes": recipes})
            return

        if path == "/api/game/shop/catalog":
            repo_root = Path(__file__).resolve().parents[2]
            from game.mvp.shop import load_catalog
            doc = load_catalog(repo_root)
            self._send_json(200, doc)
            return

        if path == "/api/game/command_result":
            q = parse_qs(u.query)
            cid = (q.get("command_id") or [""])[0]
            if not cid:
                self._send_json(400, {"error": "missing_command_id"})
                return
            audit = self._load_json("audit.json", {})
            applied = audit.get("commands_applied") if isinstance(audit, dict) else None
            if isinstance(applied, list):
                for it in applied:
                    if isinstance(it, dict) and str(it.get("id") or "") == str(cid):
                        self._send_json(200, {"found": True, "command_id": cid, "result": it.get("result")})
                        return
            self._send_json(200, {"found": False, "command_id": cid})
            return

        if path == "/api/game/workdir_check":
            if not self._is_localhost() or not _is_dev_mode():
                self._send_json(403, {"error": "dev_only"})
                return
            wd = Path(self._get_workdir())
            tmp_files = []
            try:
                tmp_files = [str(p.relative_to(wd)).replace("\\", "/") for p in wd.rglob("*.tmp") if p.is_file()]
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("workdir_check_scan_failed", str(e))
                tmp_files = []
            self._send_json(200, {"schema": "workdir_check_v1", "workdir": str(wd), "pending_tmp": tmp_files})
            return

        if path == "/api/game/leaderboard":
            q = parse_qs(u.query or "")
            try:
                limit = int((q.get("limit") or ["50"])[0] or 50)
            except (OSError, UnicodeDecodeError, ValueError):
                limit = 50
            limit = max(1, min(200, int(limit)))
            sort_by = str((q.get("sort_by") or ["score_total"])[0] or "score_total").strip()

            wd = Path(self._get_workdir())
            stats = _load_json_file(wd / "player_stats.json", {"schema":"player_stats_v0","players":{}})
            pm = (stats.get("players") or {}) if isinstance(stats, dict) else {}
            vdoc = self._load_json("villages.json", {"schema":"villages_v0","villages":{}})
            vmap = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}

            buildings_sum = {}
            bonus_map = {}
            try:
                pdoc2 = self._load_json("players.json", {"schema":"players_v0","players":{}})
                pmx = (pdoc2.get("players") or {}) if isinstance(pdoc2, dict) else {}
                if isinstance(pmx, dict):
                    for pid2, rec2 in pmx.items():
                        if not isinstance(rec2, dict):
                            continue
                        b = int(rec2.get("score_bonus") or 0)
                        if b:
                            bonus_map[str(pid2)] = int(b)
            except (OSError, UnicodeDecodeError, ValueError):
                bonus_map = {}
            if isinstance(vmap, dict):
                for _, vv in vmap.items():
                    if not isinstance(vv, dict):
                        continue
                    pid = str(vv.get("owner_id") or "")
                    if not pid or pid.startswith("npc_"):
                        continue
                    b = vv.get("buildings") if isinstance(vv.get("buildings"), dict) else {}
                    s = 0
                    for _, lv in b.items():
                        try:
                            s += int(lv or 0)
                        except (OSError, UnicodeDecodeError, ValueError) as e:
                            ops_warn("leaderboard_building_sum_parse_failed", str(e))
                            pass
                    buildings_sum[pid] = buildings_sum.get(pid, 0) + int(s)

            items = []
            if isinstance(pm, dict):
                for pid, rec in pm.items():
                    if not isinstance(rec, dict):
                        continue
                    if str(pid).startswith("npc_"):
                        continue
                    loot_total = int(rec.get("total_loot") or 0)
                    wins_total = int(rec.get("wins") or 0)
                    wins_npc_t1 = int(rec.get("npc_tier1_wins") or 0)
                    build_sum = int(buildings_sum.get(str(pid)) or 0)
                    score_bonus = int(bonus_map.get(str(pid)) or 0)
                    score_total = int(loot_total) + int(wins_total) + int(build_sum) + int(score_bonus)
                    items.append({
                        "player_id": str(pid),
                        "score_total": int(score_total),
                        "loot_total": int(loot_total),
                        "wins_total": int(wins_total),
                        "wins_npc_tier1": int(wins_npc_t1),
                        "build_sum": int(build_sum),
                        "score_bonus": int(score_bonus),
                    })
            # include players that have build_sum but no stats yet
            for pid, build_sum in buildings_sum.items():
                if any(it.get("player_id") == pid for it in items):
                    continue
                items.append({
                    "player_id": str(pid),
                    "score_total": int(build_sum),
                    "loot_total": 0,
                    "wins_total": 0,
                    "wins_npc_tier1": 0,
                    "build_sum": int(build_sum),
                    "score_bonus": int(bonus_map.get(str(pid)) or 0),
                })

            sort_key = {
                "score_total": lambda r: int(r.get("score_total") or 0),
                "loot_total": lambda r: int(r.get("loot_total") or 0),
                "wins_total": lambda r: int(r.get("wins_total") or 0),
                "wins_npc_tier1": lambda r: int(r.get("wins_npc_tier1") or 0),
                "build_sum": lambda r: int(r.get("build_sum") or 0),
                "score_bonus": lambda r: int(r.get("score_bonus") or 0),
            }.get(sort_by, lambda r: int(r.get("score_total") or 0))

            items.sort(key=sort_key, reverse=True)

            w = self._load_world()
            tick = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
            self._send_json(200, {"schema":"leaderboard_v2","tick": int(tick), "sort_by": sort_by, "items": items[:limit]})
            return

        if path == "/api/game/season/status":
            # Season standings + victory progress (read-only).
            try:
                from game.mvp.season_v1 import compute_scores, determine_winner
                from game.mvp.world_config import load_world_config
            except (OSError, UnicodeDecodeError, ValueError):
                compute_scores = None  # type: ignore
                determine_winner = None  # type: ignore
                load_world_config = None  # type: ignore

            wd = self._get_workdir()
            w = self._load_world()
            tick = int(w.get("tick") or 0) if isinstance(w, dict) else 0
            season_id = str(((w.get("season") or {}) if isinstance(w, dict) else {}).get("season_id") or "S1")

            if compute_scores is None or determine_winner is None or load_world_config is None:
                self._send_json(200, {"schema": "season_status_v1", "season_id": season_id, "tick": tick, "error": "unavailable"})
                return

            cfg = load_world_config(wd)
            season_cfg = (cfg.get("season") or {}) if isinstance(cfg, dict) else {}
            victory = (season_cfg.get("victory") or {}) if isinstance(season_cfg, dict) else {}
            mode = str(victory.get("mode") or "alliance_score")
            target = int(victory.get("target_score") or 0)

            scores = compute_scores(wd)
            win = determine_winner(scores, mode=mode, target_score=target)
            topa = scores.get("top_alliances")
            topp = scores.get("top_players")
            self._send_json(200, {
                "schema": "season_status_v1",
                "season_id": season_id,
                "tick": int(tick),
                "victory": win,
                "top_alliances": topa,
                "top_players": topp,
            })
            return

        if path == "/api/game/proposals":
            w = self._load_world()
            props = list_active_proposals(w) if isinstance(w, dict) else []
            out = [format_proposal_summary(p) for p in props] if isinstance(props, list) else []
            self._send_json(200, {"schema":"proposals_v0","items":out})
            return

        if path == "/api/game/village":
            from clients.game_api.village_route import handle_village_get as _hvg
            if _hvg(self, path, u):
                return

        if path == "/api/game/quests":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            questline = (q.get("questline") or [""])[0] or None
            if questline == "":
                questline = None
            try:
                from game.mvp.quests_v1 import compute_player_quests
                res = compute_player_quests(self._get_workdir(), player_id=str(player_id), questline=questline)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "quests_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            if not isinstance(res, dict) or not bool(res.get("ok")):
                self._send_json(400, res if isinstance(res, dict) else {"error": "quests_failed"})
                return

            response = {
                "schema": "quests_v3",
                "items": res.get("quests", []),
                "active_quest_id": res.get("active_quest_id"),
                "progress": res.get("progress", {}),
            }
            try:
                from clients.game_api.ui_labels import enrich_quest_item
                if isinstance(response.get("items"), list):
                    response["items"] = [enrich_quest_item(dict(q) if isinstance(q, dict) else q) for q in response["items"]]
            except ImportError:
                pass
            # Add questline_id if present (additive)
            if res.get("questline_id"):
                response["questline_id"] = res.get("questline_id")
            self._send_json(200, response)
            return
        
        if path == "/api/game/ui/ping":
            # Read-only UI ping endpoint for activity tracking
            if self._reject_bad_origin_for_write():
                return
            body = self._read_json_body()
            player_id = str(body.get("player_id") or "").strip()
            ping_type = str(body.get("type") or "").strip()
            
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not ping_type:
                self._send_json(400, {"error": "missing_type"})
                return
            
            # Whitelist allowed types
            allowed_types = {"UI_SEASON_META_VIEW", "UI_SEASON_END_VIEW", "UI_DUNGEON_VIEW", "UI_DUNGEON_NAVIGATE"}
            if ping_type not in allowed_types:
                self._send_json(400, {"error": "invalid_type", "allowed": list(allowed_types)})
                return
            
            try:
                # Load world.json to get current tick
                wd = self._get_workdir()
                world_path = Path(wd) / "world.json"
                try:
                    world_doc = json.loads(world_path.read_text(encoding="utf-8"))
                    tick = int(world_doc.get("tick") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    tick = 0
                
                # Write activity event
                append_activity_event(
                    workdir=str(wd),
                    event_type=ping_type,
                    tick=tick,
                    player_id=player_id,
                )
                
                self._send_json(200, {"ok": True, "tick": int(tick), "type": str(ping_type)})
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "ui_ping_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return
        
        # Daily Loop v2 endpoints
        if path == "/api/game/daily":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            
            try:
                from game.mvp.daily_quests_v2 import compute_daily_quests
                res = compute_daily_quests(self._get_workdir(), player_id=str(player_id))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "daily_quests_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            
            if not isinstance(res, dict):
                self._send_json(500, {"error": "daily_quests_failed", "detail": "invalid_result"})
                return
            
            self._send_json(200, res)
            return
        
        if path == "/api/game/daily/claim":
            if self._reject_bad_origin_for_write():
                return
            body = self._read_json_body()
            player_id = str(body.get("player_id") or "").strip()
            client_request_id = _get_client_request_id_or_fail(body)
            
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            
            try:
                from game.mvp.daily_rewards_v1 import claim_daily_reward
                result = claim_daily_reward(
                    workdir=self._get_workdir(),
                    player_id=player_id,
                    client_request_id=client_request_id,
                )
                if result.get("ok"):
                    self._send_json(200, result)
                else:
                    self._send_json(400, result)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "daily_claim_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return
        
        # Weekly Rewards v1 endpoints (config-gated)
        if path == "/api/game/weekly":
            q = parse_qs(u.query or "")
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = self._tg_guard_player(player_id)
            if guard:
                self._send_json(403, {"error": guard})
                return
            try:
                from game.mvp.weekly_rewards_v1 import compute_weekly_quest_status
                res = compute_weekly_quest_status(self._get_workdir(), player_id=str(player_id))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "weekly_status_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, res)
            return

        if path == "/api/game/weekly/claim":
            if self._reject_bad_origin_for_write():
                return
            # do_POST already read JSON into `body` for the generic API layer.
            # Re-reading would consume an already-consumed stream and crash.
            data = body if isinstance(body, dict) else {}
            player_id = str((data.get("player_id") or "")).strip()
            client_request_id = str((data.get("client_request_id") or "")).strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not client_request_id:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            guard = self._tg_guard_player(player_id)
            if guard:
                self._send_json(403, {"error": guard})
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                from game.mvp.weekly_rewards_v1 import claim_weekly_reward
                res = claim_weekly_reward(
                    self._get_workdir(),
                    player_id=player_id,
                    client_request_id=client_request_id,
                )
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "weekly_claim_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, res)
            return


        if path == "/api/game/demo/new_player_60s":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            
            try:
                # Generate deterministic script v2 (with steps)
                wd = Path(self._get_workdir())
                world_path = wd / "world.json"
                try:
                    world_doc = json.loads(world_path.read_text(encoding="utf-8"))
                    tick = int(world_doc.get("tick") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    tick = 0
                
                # Load config to check features
                from game.mvp.world_config import load_world_config
                cfg = load_world_config(str(wd))
                pve_cfg = cfg.get("pve") if isinstance(cfg.get("pve"), dict) else {}
                daily_cfg = cfg.get("daily") if isinstance(cfg.get("daily"), dict) else {}
                dd_mode = bool(pve_cfg.get("dd_mode", False))
                daily_v2_enabled = bool(daily_cfg.get("v2_enabled", False))
                
                pid = str(player_id)
                steps = []
                step_idx = 0
                
                # Step 1: Found village (or noop if exists)
                step_idx += 1
                steps.append({
                    "kind": "command",
                    "title": "Found village",
                    "command": {
                        "schema": "command_v0",
                        "id": f"demo_{pid}_{step_idx}",
                        "tick": tick,
                        "player_id": pid,
                        "type": "FOUND_VILLAGE",
                        "payload": {},
                        "client_request_id": f"demo_{pid}_{step_idx}",
                    },
                })
                
                # Step 2: Wait for village to be ready
                step_idx += 1
                steps.append({
                    "kind": "wait_ticks",
                    "title": "Wait for village",
                    "ticks": 1,
                })
                
                # Step 3: Build farm
                step_idx += 1
                steps.append({
                    "kind": "command",
                    "title": "Build farm",
                    "command": {
                        "schema": "command_v0",
                        "id": f"demo_{pid}_{step_idx}",
                        "tick": tick + 1,
                        "player_id": pid,
                        "type": "BUILD",
                        "payload": {"village_id": "v0", "building": "farm"},
                        "client_request_id": f"demo_{pid}_{step_idx}",
                    },
                })
                
                # Step 4: Wait for build
                step_idx += 1
                steps.append({
                    "kind": "wait_ticks",
                    "title": "Wait for build",
                    "ticks": 2,
                })
                
                # Step 5: Train militia
                step_idx += 1
                steps.append({
                    "kind": "command",
                    "title": "Train militia",
                    "command": {
                        "schema": "command_v0",
                        "id": f"demo_{pid}_{step_idx}",
                        "tick": tick + 3,
                        "player_id": pid,
                        "type": "TRAIN",
                        "payload": {"village_id": "v0", "unit": "militia", "count": 5},
                        "client_request_id": f"demo_{pid}_{step_idx}",
                    },
                })
                
                # Step 6: Wait for training
                step_idx += 1
                steps.append({
                    "kind": "wait_ticks",
                    "title": "Wait for training",
                    "ticks": 2,
                })
                
                # Step 7: PvE activity (DD expedition if enabled, else NPC fight)
                if dd_mode:
                    # DD expedition flow
                    step_idx += 1
                    steps.append({
                        "kind": "command",
                        "title": "Start DD expedition",
                        "command": {
                            "schema": "command_v0",
                            "id": f"demo_{pid}_{step_idx}",
                            "tick": tick + 5,
                            "player_id": pid,
                            "type": "EXPEDITION_START",
                            "payload": {"expedition_id": f"demo_exp_{pid}"},
                            "client_request_id": f"demo_{pid}_{step_idx}",
                        },
                    })
                    
                    step_idx += 1
                    steps.append({
                        "kind": "wait_ticks",
                        "title": "Wait for expedition",
                        "ticks": 1,
                    })
                    
                    step_idx += 1
                    steps.append({
                        "kind": "command",
                        "title": "Choose DD option",
                        "command": {
                            "schema": "command_v0",
                            "id": f"demo_{pid}_{step_idx}",
                            "tick": tick + 6,
                            "player_id": pid,
                            "type": "EXPEDITION_CHOOSE",
                            "payload": {"expedition_id": f"demo_exp_{pid}", "choice_id": "safe"},
                            "client_request_id": f"demo_{pid}_{step_idx}",
                        },
                    })
                else:
                    # NPC fight (simplified - would need ATTACK command with NPC target)
                    step_idx += 1
                    steps.append({
                        "kind": "note",
                        "title": "NPC fight (manual)",
                        "note": "NPC fights require ATTACK command - skipped in demo",
                    })
                
                # Step 8: Daily reward claim (if enabled)
                if daily_v2_enabled:
                    step_idx += 1
                    steps.append({
                        "kind": "wait_ticks",
                        "title": "Wait for daily reset",
                        "ticks": 1,
                    })
                    
                    step_idx += 1
                    steps.append({
                        "kind": "fetch",
                        "title": "Claim daily reward",
                        "url": "/api/game/daily/claim",
                        "method": "POST",
                        "body": {
                            "player_id": pid,
                            "client_request_id": f"demo_{pid}_{step_idx}",
                        },
                    })
                
                # Step 9: Load reports
                step_idx += 1
                steps.append({
                    "kind": "fetch",
                    "title": "Load recent reports",
                    "url": "/api/game/reports/recent?limit=10",
                })
                
                notes = [
                    "Deterministic demo flow",
                    "Safe to replay",
                    "Commands use deterministic IDs",
                ]
                
                self._send_json(200, {
                    "ok": True,
                    "schema": "demo_60s_v2",
                    "player_id": pid,
                    "tick_hint": tick,
                    "steps": steps,
                    "notes": notes,
                })
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "demo_script_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return
        
        # Progression Guard endpoint
        if path == "/api/game/progression_guard":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            
            try:
                from game.mvp.progression_guard_v1 import compute_progression_guard
                res = compute_progression_guard(self._get_workdir(), player_id=str(player_id))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "progression_guard_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            
            if not isinstance(res, dict):
                self._send_json(500, {"error": "progression_guard_failed", "detail": "invalid_result"})
                return
            
            self._send_json(200, res)
            return
        
        from clients.game_api.reports_route import handle_reports_get as _hrg
        if _hrg(self, path, u):
            return

        if path == "/api/game/status":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                # In Telegram WebApp mode, we can derive player_id from verified initData.
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = self._tg_guard_player(player_id)
            if guard:
                self._send_json(403, {"error": guard})
                return
            if _is_player_admin_locked(self._get_workdir(), player_id):
                self._send_json(403, {"error": "player_locked"})
                return

            # NOTE: Do not apply command-type rate limits in read-only endpoints.
            # Write endpoints (e.g. POST /api/game/command) are the correct place
            # for attack/hour caps. Keeping this endpoint pure avoids crashes and
            # preserves backward-compatible semantics for status/state reads.
            # Multi-Village Phase 1 (2026-07-13): optional switcher selector.
            # read_status_summary itself falls back to default-first if this
            # isn't one of the player's own villages, so no ownership check
            # is needed here -- an invalid/foreign id is simply ignored.
            active_village_id = (q.get("village_id") or [""])[0] or None
            try:
                s = read_status_summary(self._get_workdir(), player_id=player_id, active_village_id=active_village_id)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "status_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            try:
                from clients.game_api.ui_labels import enrich_status_labels
                s = enrich_status_labels(s)
            except (ImportError, TypeError, ValueError, KeyError) as e:
                _ = e
            self._send_json(200, s)
            return

        if path == "/api/game/player_flow":
            from clients.game_api.player_flow_route import handle_player_flow as _hpf
            _hpf(self, parse_qs(u.query)); return

        if path == "/api/game/ui/home":
            from clients.game_api.ui_home_route import handle_ui_home as _huh
            _huh(self, parse_qs(u.query)); return

        if path == "/api/game/ui/world":
            from clients.game_api.ui_world_route import handle_ui_world as _huw
            _huw(self, parse_qs(u.query)); return

        if path == "/api/game/tutorial":
            # Vertical Slice tutorial helper.
            #
            # IMPORTANT:
            # - This endpoint is READ-ONLY (ops surface). It must not write to truth.
            # - It is deterministic: derived only from truth files and report presence.
            #
            # Returns:
            # {
            #   "schema": "tutorial_v1",
            #   "profile": "vs1"|"",
            #   "step": {"key":...,"title":...,"text":...,"next_tab":...},
            #   "progress": {"done": int, "total": int}
            # }
            q = parse_qs(u.query or "")
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return

            workdir = self._get_workdir()
            # Determine VS profile (ops-level). We do not use _vs_ui_hide here because
            # this endpoint also wants the configured profile string.
            profile = ""
            try:
                wc_path = Path(workdir) / "world_config.json"
                if wc_path.exists():
                    wc = json.loads(wc_path.read_text(encoding="utf-8"))
                    vsconf = wc.get("vertical_slice") if isinstance(wc, dict) else None
                    if isinstance(vsconf, dict) and bool(vsconf.get("enabled", False)):
                        p = str(vsconf.get("profile") or "vs1").strip()
                        profile = p if p else "vs1"
            except (OSError, UnicodeDecodeError, ValueError):
                profile = ""

            try:
                st = read_status_summary(workdir, player_id=str(player_id))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "status_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            w = st.get("world") if isinstance(st.get("world"), dict) else {}
            v = st.get("village") if isinstance(st.get("village"), dict) else {}
            vid = str(st.get("village_id") or v.get("id") or "").strip()
            buildings = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
            troops = st.get("troops") if isinstance(st.get("troops"), dict) else {}

            # Helper checks (deterministic).
            has_village = bool(vid)
            farm_lvl = int(buildings.get("farm") or 0)
            militia = int(troops.get("militia") or 0)
            report_count = 0
            try:
                report_count = len(list_reports_for_player(workdir, player_id=str(player_id)))
            except (OSError, UnicodeDecodeError, ValueError):
                report_count = 0

            hero = {}
            try:
                hero = get_hero(workdir, owner_id=str(player_id))
                if not isinstance(hero, dict):
                    hero = {}
            except (OSError, UnicodeDecodeError, ValueError):
                hero = {}
            inv = hero.get("inventory") if isinstance(hero.get("inventory"), list) else []
            shards = hero.get("shards") if isinstance(hero.get("shards"), dict) else {}
            shards_total = int(shards.get("total") or 0)
            has_equipment = False
            has_blueprint = False
            for it in inv:
                if not isinstance(it, dict):
                    continue
                t = str(it.get("type") or "")
                if t in ("equipment", "equipment_stub"):
                    has_equipment = True
                if t == "blueprint":
                    has_blueprint = True

            # VS1 steps (player-visible flow):
            steps = [
                {"key": "register", "title": "Register", "text": "Choose a name, village name, faction and spawn tile.", "next_tab": "home"},
                {"key": "build_farm", "title": "Build a Farm", "text": "Build Farm level 1 to start a stable early economy.", "next_tab": "home"},
                {"key": "train_units", "title": "Train Units", "text": "Train at least 3 militia.", "next_tab": "home"},
                {"key": "attack_npc", "title": "Attack an NPC", "text": "Attack an NPC village and then open the report / replay.", "next_tab": "home"},
                {"key": "salvage", "title": "Salvage Loot", "text": "Salvage a dropped item into shards.", "next_tab": "hero"},
                {"key": "craft", "title": "Craft Gear", "text": "Craft one piece of gear (Forge) from shards/materials.", "next_tab": "hero"},
                {"key": "complete", "title": "You are ready", "text": "Vertical Slice onboarding complete. Explore dungeons, expeditions, market and tactics.", "next_tab": "map"},
            ]

            idx = 0
            if not has_village:
                idx = 0
            elif farm_lvl < 1:
                idx = 1
            elif militia < 3:
                idx = 2
            elif report_count < 1:
                idx = 3
            elif shards_total < 1:
                idx = 4
            elif not has_equipment:
                # If player has a blueprint but no equipment, still guide to craft.
                idx = 5
            else:
                idx = 6

            done = min(idx, 6)
            total = 6
            self._send_json(200, {"schema": "tutorial_v1", "profile": profile, "step": steps[idx], "progress": {"done": done, "total": total}})
            return

        if path == "/api/game/factions":
            repo_root = Path(__file__).resolve().parents[2]
            fp = repo_root / "game" / "content" / "factions" / "factions_v1.json"
            try:
                doc = json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else {}
            except (OSError, UnicodeDecodeError, ValueError):
                doc = {}
            self._send_json(200, {"schema": "factions_v1", "factions": doc.get("factions") or {}, "default": doc.get("default") or "ferrogoth"})
            return

        if path == "/api/game/research/effects":
            if vs_is_hidden(Path(self._get_workdir()), "research"):
                self._send_json(403, {"error": "disabled_by_vertical_slice", "surface": "research"})
                return
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            try:
                from game.mvp.research_effects_v1 import load_research_effects
                from game.mvp.world_config import load_world_config
                workdir = self._get_workdir()
                cfg = load_world_config(workdir)
                research_cfg = cfg.get("research") if isinstance(cfg.get("research"), dict) else {}
                enabled = bool(research_cfg.get("enable_effect_hooks", False))
                effects = load_research_effects(workdir, player_id) if enabled else {}
                self._send_json(200, {
                    "ok": True,
                    "schema": "research_effects_api_v1",
                    "player_id": str(player_id),
                    "enabled": enabled,
                    "effects": effects,
                })
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "research_effects_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return

        if path == "/api/game/research":
            if vs_is_hidden(Path(self._get_workdir()), "research"):
                self._send_json(403, {"error": "disabled_by_vertical_slice", "surface": "research"})
                return
            player_id = self._resolve_player_id(body)
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            repo_root = Path(__file__).resolve().parents[2]
            tech = load_tech(repo_root)
            st = get_research_state(self._get_workdir(), player_id)
            eff = compute_research_effects(repo_root=repo_root, workdir=self._get_workdir(), player_id=player_id)
            self._send_json(200, {"schema": "research_api_v1", "tech": tech.get("tech") or {}, "state": st, "effects": eff})
            return

        if path == "/api/game/spells":
            # GDD: spellbook / magic catalog (player UI)
            player_id = self._resolve_player_id(body)
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            repo_root = Path(__file__).resolve().parents[2]
            # SSOT path: game/content/magic/spells_v1.json
            spells_fp = repo_root / "game" / "content" / "magic" / "spells_v1.json"
            try:
                doc = json.loads(spells_fp.read_text(encoding="utf-8")) if spells_fp.exists() else {}
            except (OSError, UnicodeDecodeError, ValueError):
                doc = {}

            # Alchemy recipes catalog (optional)
            try:
                alch_fp = repo_root / "game" / "content" / "magic" / "alchemy_v1.json"
                alch_doc = json.loads(alch_fp.read_text(encoding="utf-8")) if alch_fp.exists() else {}
            except (OSError, UnicodeDecodeError, ValueError):
                alch_doc = {}

            # Enchant catalog (optional)
            try:
                ench_fp = repo_root / "game" / "content" / "items" / "enchant_v1.json"
                ench_doc = json.loads(ench_fp.read_text(encoding="utf-8")) if ench_fp.exists() else {}
            except (OSError, UnicodeDecodeError, ValueError):
                ench_doc = {}
            # Best-effort: include hero mana + learned spells if hero exists.
            hero = None
            try:
                hero = get_hero(self._get_workdir(), owner_id=str(player_id))
            except (OSError, UnicodeDecodeError, ValueError):
                hero = None
            mana = None
            learned = []
            if isinstance(hero, dict):
                try:
                    mana = int(hero.get("mana") or 0)
                except (OSError, UnicodeDecodeError, ValueError):
                    mana = None
                sb = hero.get("spellbook")
                if isinstance(sb, list):
                    learned = [str(x) for x in sb if str(x).strip()]
            self._send_json(200, {
                "schema": "spells_api_v1",
                "catalog": doc.get("spells") or {},
                "alchemy": (alch_doc.get("recipes") or {}) if isinstance(alch_doc, dict) else {},
                "enchant": {
                    "catalyst_key": (ench_doc.get("catalyst_key") or "") if isinstance(ench_doc, dict) else "",
                    "upgrades": (ench_doc.get("upgrades") or {}) if isinstance(ench_doc, dict) else {},
                },
                "hero_mana": mana,
                "learned": learned,
            })
            return

        if path == "/api/game/hero":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            try:
                h = get_hero(self._get_workdir(), owner_id=str(player_id))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "hero_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            if not h:
                self._send_json(200, {"exists": False})
                return
            # Derived gear UX stats: hero capacity + total elite count across owned villages.
            hero_capacity = None
            elite_total = 0
            try:
                lvl = int(h.get("level") or 1)
            except (OSError, UnicodeDecodeError, ValueError):
                lvl = 1
            hero_capacity = 50 + max(0, lvl - 1) * 10
            try:
                repo_root = Path(__file__).resolve().parents[2]
                roles_path = repo_root / "game" / "content" / "gear" / "gear_roles_v1.json"
                roles_doc = json.loads(roles_path.read_text(encoding="utf-8")) if roles_path.exists() else {}
                roles = roles_doc.get("roles") if isinstance(roles_doc, dict) else {}
                elite_units = {str(rv.get("to_unit")) for rv in (roles or {}).values() if isinstance(rv, dict) and rv.get("to_unit")}
            except (OSError, UnicodeDecodeError, ValueError):
                elite_units = set()
            try:
                villages = self._load_json("villages.json", {"schema":"villages_v1","villages":{}})
                vmap = (villages.get("villages") or {}) if isinstance(villages, dict) else {}
                for vv in vmap.values():
                    if not isinstance(vv, dict):
                        continue
                    if str(vv.get("owner_id") or "") != str(player_id):
                        continue
                    troops = vv.get("troops") if isinstance(vv.get("troops"), dict) else {}
                    for uk, uv in troops.items():
                        if str(uk) in elite_units:
                            try:
                                elite_total += int(uv or 0)
                            except (OSError, UnicodeDecodeError, ValueError):
                                elite_total += 0
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("hero_elite_total_load_failed", str(e))
                pass

            self._send_json(200, {"exists": True, "hero": h, "hero_capacity": int(hero_capacity or 0), "elite_total": int(elite_total or 0)})
            return

        if path == "/api/game/mafia":
            from clients.game_api.mafia_read_route import handle_mafia_get

            if handle_mafia_get(self, path, u.query):
                return

        if path == "/api/game/squads":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            hero_id = (q.get("hero_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            try:
                items = list_squads(self._get_workdir(), str(player_id), hero_id=str(hero_id or "") or None)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "squads_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"schema": "squads_v1", "player_id": str(player_id), "items": items})
            return

        if path == "/api/game/inventory":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            try:
                h = get_hero(self._get_workdir(), owner_id=str(player_id))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "inventory_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            inv = []
            if isinstance(h, dict):
                inv = h.get("inventory") if isinstance(h.get("inventory"), list) else []
            self._send_json(200, {"schema": "inventory_v0", "player_id": str(player_id), "items": inv})
            return

        if path == "/api/game/hero/perks_catalog":
            # Phase C2: static, read-only perks catalog (game/content/heroes/
            # perks_v1.json). Client-side Perks panel fetches once and renders
            # a class/level-gated tree; hero state (owned + points) comes from
            # /api/game/status.hero. No player_id required — the file is
            # deterministic content, not player state.
            try:
                repo_root = Path(__file__).resolve().parents[2]
                pp = repo_root / "game" / "content" / "heroes" / "perks_v1.json"
                obj = json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else {
                    "schema": "perks_v1", "version": 1, "perks": {},
                }
                if not isinstance(obj, dict):
                    obj = {"schema": "perks_v1", "version": 1, "perks": {}}
                obj.setdefault("schema", "perks_v1")
                obj.setdefault("version", 1)
                if not isinstance(obj.get("perks"), dict):
                    obj["perks"] = {}
                self._send_json(200, obj)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "perks_catalog_failed", "detail": str(e)})
            return

        if path == "/api/game/expedition_templates":
            # Read-only expedition offer catalog (v715: index enriched with
            # duration + honest reward summary — logic lives in the module).
            try:
                from clients.game_api.expedition_catalog import build_expedition_catalog
                obj = build_expedition_catalog(repo_root=Path(__file__).resolve().parents[2])
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "expedition_templates_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, obj)
            return

        

        # ---------------------------------------------------------------------
        # ALPHA expeditions API (read-only)
        # ---------------------------------------------------------------------

        if path == "/api/game/dungeon_templates":
            # Read-only dungeon template catalog (separate from expeditions).
            try:
                repo_root = Path(__file__).resolve().parents[2]
                idx = repo_root / "game" / "content" / "dungeons" / "index.json"
                obj = json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else {"schema": "dungeon_index_v1", "items": []}
                if not isinstance(obj, dict):
                    obj = {"schema": "dungeon_index_v1", "items": []}
                obj.setdefault("schema", "dungeon_index_v1")
                self._send_json(200, obj)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "dungeon_templates_failed", "detail": str(e)})
            return



        if path == "/api/game/season_quests":
            # Read-only season questline catalog (ops/content).
            try:
                repo_root = Path(__file__).resolve().parents[2]
                qp = repo_root / "game" / "content" / "season" / "questline_v1.json"
                obj = json.loads(qp.read_text(encoding="utf-8")) if qp.exists() else {"schema": "season_questline_v1", "quests": []}
                if not isinstance(obj, dict):
                    obj = {"schema": "season_questline_v1", "quests": []}
                obj.setdefault("schema", "season_questline_v1")
                if not isinstance(obj.get("quests"), list):
                    obj["quests"] = []
                self._send_json(200, obj)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "season_quests_failed", "detail": str(e)})
            return


        if path == "/api/game/season/content":
            # Read-only season content pack (daily/weekly loops) for UI.
            # This is static content and must be deterministic.
            try:
                repo_root = Path(__file__).resolve().parents[2]
                cp = repo_root / "game" / "content" / "season" / "content_pack_v1.json"
                obj = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {
                    "schema": "season_content_pack_v1",
                    "version": 1,
                    "daily": [],
                    "weekly": [],
                    "rotations": {"dungeons": [], "pvp": []},
                }
                if not isinstance(obj, dict):
                    obj = {
                        "schema": "season_content_pack_v1",
                        "version": 1,
                        "daily": [],
                        "weekly": [],
                        "rotations": {"dungeons": [], "pvp": []},
                    }
                obj.setdefault("schema", "season_content_pack_v1")
                obj.setdefault("version", 1)
                if not isinstance(obj.get("daily"), list):
                    obj["daily"] = []
                if not isinstance(obj.get("weekly"), list):
                    obj["weekly"] = []
                rots = obj.get("rotations")
                if not isinstance(rots, dict):
                    rots = {}
                rots.setdefault("dungeons", [])
                rots.setdefault("pvp", [])
                if not isinstance(rots.get("dungeons"), list):
                    rots["dungeons"] = []
                if not isinstance(rots.get("pvp"), list):
                    rots["pvp"] = []
                obj["rotations"] = rots
                self._send_json(200, obj)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "season_content_failed", "detail": str(e)})
            return


        if path == "/api/game/dungeons":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                # In Telegram mode, derive player_id from verified initData.
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._guard_private_player_read(player_id):
                return
            if _is_player_admin_locked(self._get_workdir(), player_id):
                self._send_json(403, {"error": "player_locked"})
                return
            doc = self._load_json("dungeons.json", {"schema": "dungeons_v1", "items": []})
            # P33: auto-promote TRAVELING runs to ACTIVE once arrive_tick has passed (best-effort, deterministic).
            try:
                w = self._load_json("world.json", {})
                cur_tick = int((w.get("tick") if isinstance(w, dict) else 0) or 0)
            except (OSError, UnicodeDecodeError, ValueError):
                cur_tick = 0
            items = (doc.get("items") or []) if isinstance(doc, dict) else []
            out_items = []
            changed = False
            for it in items:
                if not isinstance(it, dict):
                    continue
                if str(it.get("owner_id") or "") != str(player_id):
                    continue
                if str(it.get("status") or "") == "TRAVELING":
                    try:
                        arrive = int(it.get("arrive_tick") or it.get("eta_tick") or 0)
                    except (OSError, UnicodeDecodeError, ValueError):
                        arrive = 0
                    if cur_tick >= arrive:
                        it["status"] = "ACTIVE"
                        changed = True
                out_items.append(it)
            # NOTE(v16): API is a projection layer. It must not mutate truth files (dungeons.json).
            # Promotion from TRAVELING->ACTIVE is applied by tick; here we only project the status.
            self._send_json(200, {"schema": "dungeons_v1", "items": out_items})
            return

        # Belief tests: expeditions API must be explicit about missing player_id.
        # Endpoint: GET /api/game/expeditions/dd_state
        if path == "/api/game/expeditions/dd_state":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            # Minimal deterministic payload; deeper content can be layered on later.
            self._send_json(200, {"ok": True, "player_id": str(player_id), "dd_state": {}})
            return

        # KROK 71: API endpoint for dungeon run state
        if path == "/api/game/squad_gear":
            # D3: read-only, player-scoped squad-workshop projection. The
            # selected_gear/quantity what-if is computed SERVER-side by the
            # shared combat truth (squad_gear_projection_v1) — the client never
            # multiplies stats itself. Authorize before reading any store.
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._guard_private_player_read(str(player_id)):
                return
            try:
                sel_gear = str((q.get("selected_gear") or [""])[0] or "")
                sel_qty = int((q.get("quantity") or ["0"])[0] or 0)
            except (ValueError, TypeError):
                self._send_json(400, {"error": "bad_selection"})
                return
            workdir = self._resolve_workdir(u, player_id=str(player_id))
            try:
                from game.gear.squad_gear_projection_v1 import squad_gear_projection
                proj = squad_gear_projection(
                    workdir=str(workdir), player_id=str(player_id),
                    village_id=str((q.get("village_id") or [""])[0] or ""),
                    selected_gear=sel_gear, selected_quantity=sel_qty,
                    repo_root=Path(_repo_root()))
                self._send_json(200, proj)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError):
                self._send_json(500, {"error": "squad_gear_projection_failed"})
            return

        if path == "/api/game/army/mission":
            q = parse_qs(u.query)
            player_id = str((q.get("player_id") or [""])[0] or "")
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._guard_private_player_read(player_id):
                return
            try:
                x = int((q.get("x") or ["0"])[0])
                y = int((q.get("y") or ["0"])[0])
                militia = int((q.get("militia") or ["0"])[0])
                archer = int((q.get("archer") or ["0"])[0])
            except (TypeError, ValueError):
                self._send_json(400, {"error": "bad_mission_selection"})
                return
            try:
                from game.mvp.army_mission_v1 import build_army_mission
                status = read_status_summary(
                    str(self._resolve_workdir(u, player_id=player_id)), player_id)
                self._send_json(200, build_army_mission(
                    status=status, x=x, y=y, militia=militia, archer=archer))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError):
                self._send_json(500, {"error": "army_mission_projection_failed"})
            return

        if path == "/api/game/dungeon_run":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            # D1.2.2: private player-scoped read — authorize BEFORE reading world,
            # dungeon_runs or items (same guard as /api/game/onboarding/state).
            if not self._guard_private_player_read(player_id):
                return
            try:
                x = int((q.get("x") or [""])[0] or 0)
                y = int((q.get("y") or [""])[0] or 0)
            except (OSError, ValueError, TypeError, KeyError):
                self._send_json(400, {"error": "bad_coords"})
                return
            workdir = self._resolve_workdir(u, player_id=str(player_id))
            try:
                # D1.2.1: GET is strictly READ-ONLY. read_dungeon_run never creates a
                # run, never resets FAILED state, never consumes a key. Run creation
                # belongs exclusively to accepted DUNGEON_RAID execution
                # (get_or_create_dungeon_run). No read_status_summary here either —
                # it rewrites items.json/villager_pools.json as a side effect.
                from game.mvp.dungeon_raid import read_dungeon_run
                # NOTE: get_tile is the module-level import (a local import here
                # would shadow the name for ALL of do_GET -> UnboundLocalError
                # in later routes).
                wd = Path(workdir)
                world_doc = {}
                wp = wd / "world.json"
                if wp.exists():
                    try:
                        world_doc = json.loads(wp.read_text(encoding="utf-8"))
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                        world_doc = {}
                if not isinstance(world_doc, dict):
                    world_doc = {}
                world = {"tick": int(world_doc.get("tick") or 0),
                         "seed": world_doc.get("seed")}
                run = read_dungeon_run(str(workdir), str(player_id), x, y)
                tile = self._get_tile_world_aware(x, y, world_doc.get("seed") or "1", workdir=workdir)
                poi = tile.get("poi") if isinstance(tile, dict) else None
                dungeon = poi if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon" else None
                required_key = None
                player_owns_key = False
                if isinstance(dungeon, dict):
                    required_key = f"key/dungeon_t{int(dungeon.get('tier') or 1)}"
                    ip = wd / "items.json"
                    if ip.exists():
                        try:
                            idoc = json.loads(ip.read_text(encoding="utf-8"))
                            fung = (((idoc.get("players") or {}).get(str(player_id)) or {})
                                    .get("fungible") or {})
                            player_owns_key = int(fung.get(required_key) or 0) > 0
                        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                            player_owns_key = False
                self._send_json(200, {"run": run, "world": world, "dungeon": dungeon,
                                      "required_key": required_key,
                                      "player_owns_key": bool(player_owns_key)})
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError):
                self._send_json(500, {"error": "dungeon_run_failed"})
            return

        # Specific dungeon endpoints (must be before startswith check)
        if path == "/api/game/dungeons/state":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._guard_private_player_read(str(player_id)):
                return
            try:
                x = int((q.get("x") or ["0"])[0])
                y = int((q.get("y") or ["0"])[0])
            except (OSError, UnicodeDecodeError, ValueError):
                self._send_json(400, {"error": "invalid_coords"})
                return
            try:
                wd = Path(self._get_workdir())
                world = self._load_json("world.json", {"schema": "world_v0", "tick": 0, "seed": 1})
                tick = int(world.get("tick") or 0)
                seed = int(world.get("seed") or 1)
                
                # Check if POI is valid dungeon (get_tile imported at top-level, signature: get_tile(x, y, world_seed))
                tile = self._get_tile_world_aware(x, y, seed, workdir=wd)
                # Research state (player-facing progress loop)
                try:
                    rdoc = self._load_json('research.json', {'schema': 'research_v1', 'items': {}})
                    items = rdoc.get('items') if isinstance(rdoc, dict) else None
                    st = items.get(str(player_id)) if isinstance(items, dict) else None
                    if isinstance(st, dict):
                        active = st.get('active') if isinstance(st.get('active'), dict) else None
                        comp = st.get('completed') if isinstance(st.get('completed'), list) else []
                        comp = [str(x) for x in comp if isinstance(x, str)]
                        claimed = st.get('claimed') if isinstance(st.get('claimed'), list) else []
                        claimed = [str(x) for x in claimed if isinstance(x, str)]
                        unclaimed = [x for x in comp if x and x not in set(claimed)]
                        research_state = {
                            'active': active,
                            'completed': comp,
                            'completed_unclaimed': sorted(unclaimed),
                        }
                except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                    research_state = {"active": None, "completed": [], "completed_unclaimed": []}

                poi = tile.get("poi") if isinstance(tile, dict) else None
                
                if not poi or str(poi.get("kind") or "") != "dungeon":
                    self._send_json(200, {
                        "ok": True,
                        "schema": "dungeon_state_v1",
                        "tick": tick,
                        "player_id": str(player_id),
                        "poi": None,
                        "can_start": False,
                        "requires": {},
                        "command": None,
                        "notes": ["not_dungeon_poi"]
                    })
                    return
                
                tier = int(poi.get("tier") or 1)
                poi_id = f"dng_{x}_{y}"
                
                # Check if player has key
                keys: Dict[str, int] = {}
                try:
                    from game.mvp.status_cli import _load_items_fungible_for_player
                    keys = _load_items_fungible_for_player(wd, player_id=str(player_id))
                except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    keys = {}
                
                # Check key requirement
                key_tier = f"t{tier}"
                key_id = f"key/dungeon_t{tier}"
                has_key = keys.get(key_id, 0) > 0
                can_start = (tier == 1) or has_key
                
                requires = {}
                if tier >= 2:
                    requires["key_tier"] = key_tier
                
                # Check gating
                notes = []
                try:
                    from game.mvp.world_config import load_world_config
                    cfg = load_world_config(str(wd))
                    dungeon_cfg = cfg.get("dungeon") if isinstance(cfg, dict) else {}
                    if not isinstance(dungeon_cfg, dict):
                        dungeon_cfg = {}
                    run_enabled = bool(dungeon_cfg.get("run_enabled", False))
                    if not run_enabled:
                        can_start = False
                        notes.append("dungeon_run_disabled")
                except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    ops_warn("dungeon_run_config_load_failed", str(e))
                    pass
                
                # Generate deterministic command
                command = None
                if can_start:
                    # Deterministic command ID: dng_<player_id>_<tick>_<x>_<y>_<tier>
                    cmd_id = f"dng_{str(player_id).replace(':', '_')}_{tick}_{x}_{y}_{tier}"
                    command = {
                        "schema": "command_v0",
                        "id": cmd_id,
                        "tick": tick,
                        "player_id": str(player_id),
                        "type": "DUNGEON_RAID",
                        "payload": {
                            "x": int(x),
                            "y": int(y),
                            "troops": {},  # Will be filled by UI
                            "choice": "hold"  # Default choice
                        }
                    }
                
                self._send_json(200, {
                    "ok": True,
                    "schema": "dungeon_state_v1",
                    "tick": tick,
                    "player_id": str(player_id),
                    "poi": {
                        "poi_id": poi_id,
                        "x": int(x),
                        "y": int(y),
                        "tier": tier
                    },
                    "can_start": can_start,
                    "requires": requires,
                    "command": command,
                    "notes": notes
                })
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "dungeon_state_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

        # Specific dungeon endpoints (must be before startswith check)
        if path == "/api/game/dungeons/navigator":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._guard_private_player_read(str(player_id)):
                return
            try:
                wd = Path(self._get_workdir())
                world = self._load_json("world.json", {"schema": "world_v0", "tick": 0, "seed": 1})
                tick = int(world.get("tick") or 0)
                
                # Load player keys from items.json (fungible) — read-only; never ensure_items_doc.
                keys: Dict[str, int] = {}
                ip = wd / "items.json"
                if ip.exists():
                    try:
                        idoc = json.loads(ip.read_text(encoding="utf-8"))
                        fung = (((idoc.get("players") or {}).get(str(player_id)) or {})
                                .get("fungible") or {})
                        if isinstance(fung, dict):
                            keys = {str(k): int(v or 0) for k, v in fung.items()}
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                        keys = {}
                
                # Extract key counts by tier
                keys_by_tier: Dict[str, int] = {}
                for key_name, qty in keys.items():
                    if isinstance(key_name, str) and "key" in key_name.lower():
                        if "tier_2" in key_name or "t2" in key_name:
                            keys_by_tier["t2"] = keys_by_tier.get("t2", 0) + int(qty or 0)
                        elif "tier_3" in key_name or "t3" in key_name:
                            keys_by_tier["t3"] = keys_by_tier.get("t3", 0) + int(qty or 0)
                        elif "dungeon_key" in key_name:
                            # Generic dungeon key - assume tier 2
                            keys_by_tier["t2"] = keys_by_tier.get("t2", 0) + int(qty or 0)
                
                # Load POIs from ui/map_pois_v1.json or generate
                pois: List[Dict[str, Any]] = []
                poi_file = wd / "ui" / "map_pois_v1.json"
                if poi_file.exists():
                    try:
                        poi_doc = json.loads(poi_file.read_text(encoding="utf-8"))
                        pois = poi_doc.get("pois") if isinstance(poi_doc, dict) else []
                        if not isinstance(pois, list):
                            pois = []
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        pois = []
                
                # If no POIs file, generate from map (bounded scan)
                if not pois:
                    try:
                        # get_tile imported at top-level, no indented import
                        seed = int(world.get("seed") or 1)
                        # Scan bounded area (-30 to 30)
                        for y in range(-30, 31):
                            for x in range(-30, 31):
                                tile = self._get_tile_world_aware(x, y, seed, workdir=wd)
                                if isinstance(tile, dict):
                                    poi = tile.get("poi")
                                    if isinstance(poi, dict) and str(poi.get("kind") or "") == "dungeon":
                                        tier = int(poi.get("tier") or 1)
                                        pois.append({
                                            "x": int(x),
                                            "y": int(y),
                                            "tier": tier,
                                            "template_key": str(poi.get("template_key") or ""),
                                        })
                    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        # Explicit error handling: POI generation failed, continue with empty list
                        _ = e  # Acknowledge exception
                
                # Get player village center for distance calculation
                villages_doc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                villages = villages_doc.get("villages") if isinstance(villages_doc, dict) else {}
                if not isinstance(villages, dict):
                    villages = {}
                cx, cy = 0, 0
                for vid, vv in sorted(villages.items(), key=lambda kv: str(kv[0])):
                    if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id):
                        try:
                            cx, cy = int(vv.get("x") or 0), int(vv.get("y") or 0)
                            break
                        except (OSError, UnicodeDecodeError, ValueError) as e:
                            ops_warn("dungeon_navigator_village_coords_parse_failed", str(e))
                            pass
                
                # Calculate distances and match keys to POIs
                recommended: List[Dict[str, Any]] = []
                notes: List[str] = []
                
                for poi in pois:
                    if not isinstance(poi, dict):
                        continue
                    poi_x = int(poi.get("x") or 0)
                    poi_y = int(poi.get("y") or 0)
                    poi_tier = int(poi.get("tier") or 1)
                    
                    # Manhattan distance
                    distance = abs(poi_x - cx) + abs(poi_y - cy)
                    
                    # Match key to tier
                    key_tier = f"t{poi_tier}"
                    has_key = keys_by_tier.get(key_tier, 0) > 0
                    
                    # Only recommend if player has matching key or tier 1 (no key needed)
                    if poi_tier == 1 or has_key:
                        poi_id = f"dng_{poi_x}_{poi_y}"
                        reason = "nearest_key_match" if has_key else "tier_1_no_key"
                        recommended.append({
                            "poi_id": poi_id,
                            "x": poi_x,
                            "y": poi_y,
                            "tier": poi_tier,
                            "distance": distance,
                            "reason": reason,
                        })
                
                # Sort: distance asc, poi_id asc (deterministic)
                recommended.sort(key=lambda r: (int(r.get("distance") or 999999), str(r.get("poi_id") or "")))
                
                # Generate notes
                if not keys_by_tier.get("t2", 0) and not keys_by_tier.get("t3", 0):
                    notes.append("need_key_t2")
                if recommended:
                    notes.append("nearest_poi_found")
                else:
                    notes.append("no_poi_found")
                
                self._send_json(200, {
                    "ok": True,
                    "schema": "dungeon_navigator_v1",
                    "tick": tick,
                    "player_id": str(player_id),
                    "keys": keys_by_tier,
                    "recommended": recommended[:10],  # Top 10
                    "notes": notes,
                })
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                self._send_json(500, {"error": "dungeon_navigator_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return

        if path == "/api/game/dungeons/recent":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._guard_private_player_read(str(player_id)):
                return
            try:
                limit = int((q.get("limit") or ["10"])[0])
                limit = max(1, min(200, limit))
                wd = Path(self._get_workdir())
                items: List[Dict[str, Any]] = []
                
                # KROK 3: Primárně čti z SSOT (dungeon_runs.json)
                runs_file = wd / "dungeon_runs.json"
                if runs_file.exists():
                    try:
                        runs_doc = json.loads(runs_file.read_text(encoding="utf-8"))
                        runs = runs_doc.get("runs") if isinstance(runs_doc, dict) else {}
                        if not isinstance(runs, dict):
                            runs = {}
                        
                        # Filtruj podle player_id a pouze completed runs (CLEARED/FAILED)
                        for run_id, run in sorted(runs.items(), key=lambda kv: str(kv[0])):
                            if not isinstance(run, dict):
                                continue
                            run_player_id = str(run.get("player_id") or "")
                            if run_player_id != str(player_id):
                                continue
                            status = str(run.get("status") or "")
                            # CONTRACT-21 (2026-07-17, iter-5 G1): ACTIVE runs are
                            # included too — a room win mid-run was invisible here,
                            # so the client could never offer "continue to room N"
                            # and the 3-room CLEAR (where the gear drops) was
                            # unreachable by clicking. ACTIVE items carry the room
                            # the run is waiting on; a run with no battle yet
                            # (event_id None, room 1 untouched) stays hidden.
                            if status not in ("CLEARED", "FAILED", "ACTIVE"):
                                continue

                            ended_tick = run.get("ended_tick")
                            if status in ("CLEARED", "FAILED") and ended_tick is None:
                                continue  # Skip incomplete terminal runs
                            if status == "ACTIVE" and not run.get("event_id"):
                                continue  # No room resolved yet — nothing to show

                            _gb = run.get("gear_bonus") if isinstance(run.get("gear_bonus"), dict) else {}
                            items.append({
                                "run_id": str(run_id),
                                "event_id": str(run.get("event_id") or run_id),
                                "tick": int(ended_tick or run.get("started_tick") or 0),
                                "status": status,
                                "dungeon_tier": int(run.get("tier") or 0),
                                "dungeon_room": int(run.get("room") or 0),
                                "x": int(run.get("x") or 0),
                                "y": int(run.get("y") or 0),
                                "winner": str(run.get("winner") or "?"),
                                "poi_id": str(run.get("poi_id") or f"dng_{run.get('x', 0)}_{run.get('y', 0)}"),
                                "outcome": str(run.get("outcome") or "?"),
                                # D2: authoritative gear contribution of the last battle.
                                "gear_damage_bonus_pct": int(_gb.get("damage_bonus_pct") or 0),
                                "gear_items": [str(i.get("name") or "") for i in (_gb.get("items") or []) if isinstance(i, dict)],
                                # D3: squad-gear contribution + survivors of the last battle.
                                "squad_gear_delta": dict((run.get("squad") or {}).get("gear_delta") or {})
                                if isinstance(run.get("squad"), dict) else {},
                                "squad_survivors": dict((run.get("squad") or {}).get("survivors") or {})
                                if isinstance(run.get("squad"), dict) else {},
                            })
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        # Fallback to report scan if SSOT read fails (malformed JSON guard)
                        _ = e  # Acknowledge exception
                        # Note: Continue to fallback scan for backward compatibility (PART 3B: guard exists but allows fallback)
                
                # Backward compatibility: fallback to report scan if SSOT is empty or missing
                if not items:
                    reports_dir = wd / "reports"
                    if reports_dir.exists() and reports_dir.is_dir():
                        # List all JSON files deterministically (sorted by filename)
                        files = sorted(reports_dir.glob("*.json"))
                        # Read last N files (newest by filename, assuming lexicographic ordering)
                        candidates = files[-limit * 2:] if len(files) > limit * 2 else files
                        for p in candidates:
                            try:
                                r = json.loads(p.read_text(encoding="utf-8"))
                            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                                # Explicit error handling: skip invalid file
                                _ = e  # Acknowledge exception
                                continue
                            if not isinstance(r, dict):
                                continue
                            # Filter dungeon reports
                            schema = str(r.get("schema") or "")
                            kind = str(r.get("kind") or "")
                            dungeon_tier = r.get("dungeon_tier")
                            dungeon_room = r.get("dungeon_room")
                            report_player_id = str(r.get("player_id") or r.get("attacker_id") or "")
                            
                            # Include if: kind == "dungeon" OR dungeon_report_v0 OR report_v0 with dungeon_tier
                            is_dungeon = False
                            if kind == "dungeon":
                                is_dungeon = True
                            elif schema == "dungeon_report_v0":
                                is_dungeon = True
                            elif schema == "report_v0" and (dungeon_tier is not None or dungeon_room is not None):
                                is_dungeon = True
                            
                            if is_dungeon and report_player_id == str(player_id):
                                tick = int(r.get("tick") or 0)
                                event_id = str(r.get("event_id") or r.get("id") or p.stem)
                                items.append({
                                    "run_id": str(event_id),  # Use event_id as run_id fallback
                                    "event_id": event_id,
                                    "tick": tick,
                                    "dungeon_tier": int(dungeon_tier) if dungeon_tier is not None else None,
                                    "dungeon_room": int(dungeon_room) if dungeon_room is not None else None,
                                    "x": int(r.get("x") or 0) if r.get("x") is not None else None,
                                    "y": int(r.get("y") or 0) if r.get("y") is not None else None,
                                    "winner": str(r.get("winner") or "?"),
                                    "poi_id": f"dng_{r.get('x', 0)}_{r.get('y', 0)}" if r.get("x") is not None and r.get("y") is not None else None,
                                    "file": p.name,
                                })
                
                # Sort: ended_tick desc (or tick desc for fallback), then run_id asc (deterministic)
                items.sort(key=lambda x: (-int(x.get("tick") or 0), str(x.get("run_id") or x.get("event_id") or "")))
                items = items[:limit]
                self._send_json(200, {"ok": True, "items": items})
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                self._send_json(500, {"error": "dungeons_recent_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return

        if path.startswith("/api/game/dungeons/"):
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not self._guard_private_player_read(player_id):
                return
            if _is_player_admin_locked(self._get_workdir(), player_id):
                self._send_json(403, {"error": "player_locked"})
                return
            dungeon_id = path[len("/api/game/dungeons/"):]
            doc = self._load_json("dungeons.json", {"schema": "dungeons_v1", "items": []})
            try:
                w = self._load_json("world.json", {})
                cur_tick = int((w.get("tick") if isinstance(w, dict) else 0) or 0)
            except (OSError, UnicodeDecodeError, ValueError):
                cur_tick = 0
            items = (doc.get("items") or []) if isinstance(doc, dict) else []
            hit = None
            for it in items:
                if isinstance(it, dict) and str(it.get("dungeon_id") or "") == str(dungeon_id):
                    hit = it
                    break
            if not hit:
                self._send_json(404, {"error": "dungeon_not_found"})
                return
            if str(hit.get("owner_id") or "") != str(player_id):
                self._send_json(403, {"error": "forbidden"})
                return
            # P33: promote TRAVELING -> ACTIVE after arrival.
            if isinstance(hit, dict) and str(hit.get("status") or "") == "TRAVELING":
                try:
                    arrive = int(hit.get("arrive_tick") or hit.get("eta_tick") or 0)
                except (OSError, UnicodeDecodeError, ValueError):
                    arrive = 0
                if cur_tick >= arrive:
                    hit["status"] = "ACTIVE"
                    # NOTE(v16): projection only; do not persist to truth here.
            resp = {"schema": "dungeon_run_v1", "item": hit}
            # Scene preview for ACTIVE runs
            try:
                if str(hit.get("status") or "") == "ACTIVE":
                    repo_root = Path(__file__).resolve().parents[2]
                    key = str(hit.get("template_key") or "")
                    step_idx = int(hit.get("step_idx") or 0)
                    tp = repo_root / "game" / "content" / "dungeons" / f"dungeon_{key}.json"
                    if tp.exists():
                        tmpl = json.loads(tp.read_text(encoding="utf-8"))
                        steps = (tmpl.get("steps") or []) if isinstance(tmpl, dict) else []
                        if 0 <= step_idx < len(steps) and isinstance(steps[step_idx], dict):
                            step = steps[step_idx]
                            resp["scene"] = {"step_id": step.get("id"), "text": step.get("text"), "options": step.get("options") or []}
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("expedition_dd_state_load_failed", str(e))
                pass
            self._send_json(200, resp)
            return


        if path == "/api/game/expeditions":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            workdir = self._resolve_workdir(u, player_id=str(player_id))
            p = Path(workdir) / "expeditions.json"
            if not p.exists():
                self._send_json(200, {"schema": "expeditions_v1", "items": []})
                return
            try:
                obj = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "expeditions_invalid_json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            items = obj.get("items") if isinstance(obj, dict) else []
            if not isinstance(items, list):
                items = []
            world = self._load_world()
            now_tick = int(world.get("tick", 0) or 0)
            out_items = []
            for it in items:
                if not (isinstance(it, dict) and it.get("owner_id") == str(player_id)):
                    continue
                x = dict(it)
                try:
                    arrive = int(x.get("arrive_tick", 0) or 0)
                except (OSError, UnicodeDecodeError, ValueError):
                    arrive = 0
                # Deterministic ETA in ticks (never wall-clock).
                if str(x.get("status") or "") in ("SENT",):
                    x["eta_ticks"] = max(0, arrive - now_tick)
                else:
                    x["eta_ticks"] = 0
                out_items.append(x)
            self._send_json(200, {"schema": "expeditions_v1", "items": out_items, "now_tick": now_tick})
            return

        if path.startswith("/api/game/expeditions/"):
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            expedition_id = path[len("/api/game/expeditions/"):]
            workdir = self._resolve_workdir(u, player_id=str(player_id))
            p = Path(workdir) / "expeditions.json"
            if not p.exists():
                self._send_json(404, {"error": "not_found"})
                return
            try:
                obj = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "expeditions_invalid_json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            items = obj.get("items") if isinstance(obj, dict) else []
            if not isinstance(items, list):
                items = []
            it = None
            for x in items:
                if isinstance(x, dict) and x.get("expedition_id") == expedition_id and x.get("owner_id") == str(player_id):
                    it = x
                    break
            if not it:
                self._send_json(404, {"error": "not_found"})
                return
            world = self._load_world()
            now_tick = int(world.get("tick", 0) or 0)
            # Augment with a derived scene/cta for UI (best-effort).
            exp = dict(it)
            try:
                arrive = int(exp.get("arrive_tick", 0) or 0)
            except (OSError, UnicodeDecodeError, ValueError):
                arrive = 0
            if str(exp.get("status") or "") in ("SENT",):
                exp["eta_ticks"] = max(0, arrive - now_tick)
            else:
                exp["eta_ticks"] = 0
            resp = {"expedition": exp, "now_tick": now_tick}
            st = str(it.get("status") or "")
            if st == "ARRIVED":
                resp["cta"] = "READY_TO_START"
            elif st == "IN_PROGRESS":
                resp["cta"] = "NEEDS_CHOICE"
            elif st == "SENT":
                resp["cta"] = "TRAVELING"
            elif st == "RESOLVED":
                resp["cta"] = "RESOLVED"
            # Scene for IN_PROGRESS
            if st == "IN_PROGRESS":
                try:
                    repo_root = Path(__file__).resolve().parents[2]
                    key = str(it.get("expedition_key") or "")
                    step_id = str(it.get("current_step_id") or "")
                    tp = repo_root / "game" / "content" / "expeditions" / f"{key}.json"
                    if tp.exists() and step_id:
                        tmpl = json.loads(tp.read_text(encoding="utf-8"))
                        steps = (tmpl.get("steps") or []) if isinstance(tmpl, dict) else []
                        step = None
                        for s in steps:
                            if isinstance(s, dict) and str(s.get("id") or "") == step_id:
                                step = s
                                break
                        if step:
                            resp["current_scene"] = {
                                "step_id": step.get("id"),
                                "text": step.get("text"),
                                "choices": step.get("choices") or [],
                                "is_end": bool(step.get("is_end") or False),
                            }
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("expedition_dd_run_load_failed", str(e))
                    pass
            self._send_json(200, resp)
            return



        # ---------------------------------------------------------------------
        # Player belief summary (read-only, work_root scoped)
        # ---------------------------------------------------------------------
        # Compatibility aliases:
        # - Some UI builds historically requested malformed belief endpoints such as:
        #     /api/game/belief_player_id=<pid>
        #     /api/game/belief?player_id=<pid>
        #     /api/game/belief/<pid>
        #   The belief summary is work_root-scoped (single-world) and therefore does
        #   not need a player_id; accept these aliases and serve the same payload.
        is_belief_summary_alias = False
        if path == "/api/game/belief/summary":
            is_belief_summary_alias = True
        elif path == "/api/game/belief":
            is_belief_summary_alias = True
        elif path.startswith("/api/game/belief/"):
            # e.g. /api/game/belief/<player_id>
            is_belief_summary_alias = True
        elif path.startswith("/api/game/belief_player_id="):
            # Malformed legacy UI path
            is_belief_summary_alias = True

        if is_belief_summary_alias:
            # Source of truth: work_root/reports/player_belief_summary.json
            # This endpoint is intentionally simple and human-parseable.
            wd = Path(self._get_workdir())

            work_root = None
            env_root = (os.environ.get("AURION_DATA_DIR") or "").strip()
            if env_root:
                pr = Path(env_root)
                if pr.exists():
                    work_root = pr
            if work_root is None:
                work_root = wd.parent

            report_path = work_root / "reports" / "player_belief_summary.json"
            if not report_path.exists() or (not report_path.is_file()):
                # Best-effort UI endpoint: when the world is not bootstrapped yet,
                # return a deterministic "not_ready" payload instead of 404.
                # 404 propagates into UI_ERROR even though this is expected pre-bootstrap.
                self._send_json(200, {"ok": False, "error": "not_ready"})
                return

            try:
                obj = json.loads(report_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                self._send_json(500, {"ok": False, "error": "unreadable"})
                return

            if not isinstance(obj, dict):
                self._send_json(500, {"ok": False, "error": "invalid"})
                return

            # Do not leak absolute paths; return report content as-is.
            self._send_json(200, obj)
            return

        if path == "/api/game/events":
            # Read-only event feed for UI/debug.
            q = parse_qs(u.query or "")
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = None if self._is_internal_local_bot() else self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return

            try:
                since = int((q.get("since") or ["0"])[0] or 0)
            except (OSError, UnicodeDecodeError, ValueError):
                since = 0
            if since < 0:
                since = 0

            wd = Path(self._get_workdir())
            p = wd / "events.jsonl"
            if not p.exists():
                self._send_json(200, {"events": [], "cursor": int(since), "next_cursor": int(since)})
                return
            try:
                lines = p.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError, ValueError):
                lines = []
            if since > len(lines):
                since = len(lines)
            allow_types = {
                "RESOURCE_TICK",
                "BUILD_DONE",
                "BUILD_FINISHED",
                "TRAIN_DONE",
                "TRAIN_COMPLETE",
                "BATTLE_RESOLVE",
                "BATTLE_RESOLVED",
                "HERO_CREATED",
                "EXPEDITION_SENT",
                "EXPEDITION_ARRIVED",
                "EXPEDITION_RESOLVED",
                "COMMAND_REJECTED",
            }
            out = []
            for i in range(since, len(lines)):
                try:
                    ev = json.loads(lines[i])
                except (OSError, UnicodeDecodeError, ValueError):
                    continue
                if not isinstance(ev, dict):
                    continue
                t = str(ev.get("type") or "")
                if t in allow_types:
                    out.append(ev)
            self._send_json(200, {"events": out, "cursor": int(since), "next_cursor": int(len(lines))})
            return
        if path == "/api/game/inbox":
            # Lightweight inbox: recent events relevant to the player.
            # WebApp mode: player_id derived from verified initData.
            # Local internal bot: allow explicit player_id query.
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if player_id and (self._is_internal_local_bot() or self.client_address[0] == "127.0.0.1"):
                pid = str(player_id)
            else:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is None:
                    self._send_json(403, {"error": "unauthorized"})
                    return
                pid = player_id_from_telegram_user(int(uid))

            guard = None if (self._is_internal_local_bot() or (player_id and self.client_address[0] == "127.0.0.1")) else self._tg_guard_player(pid)
            if guard:
                self._send_json(403, {"error": guard})
                return

            wd = Path(self._get_workdir())
            evp = wd / "events.jsonl"
            if not evp.exists():
                self._send_json(200, {"events": []})
                return
            # Cursor-based inbox (MVP scaling): we keep per-player cursor in a small json file.
            cur_file = wd / "inbox_cursor.json"
            try:
                curs = json.loads(cur_file.read_text(encoding="utf-8")) if cur_file.exists() else {}
            except (OSError, UnicodeDecodeError, ValueError):
                curs = {}
            if not isinstance(curs, dict):
                curs = {}
            q_cursor = (q.get("cursor") or [""])[0]
            if str(q_cursor).strip() != "":
                try:
                    cursor = int(str(q_cursor).strip())
                except (OSError, UnicodeDecodeError, ValueError):
                    cursor = int(curs.get(pid, 0) or 0)
            else:
                cursor = int(curs.get(pid, 0) or 0)

            out = []
            last_rejected = None
            try:
                lines = evp.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError, ValueError):
                lines = []
            if cursor < 0:
                cursor = 0
            if cursor > len(lines):
                cursor = len(lines)

            # scan forward from cursor (inbox stream)
            for line in lines[cursor:]:
                try:
                    ev = json.loads(line)
                except (OSError, UnicodeDecodeError, ValueError):
                    continue
                if not isinstance(ev, dict):
                    continue
                t = str(ev.get("type") or "")
                if t not in (
                    "EXPEDITION_SENT", "EXPEDITION_ARRIVED", "EXPEDITION_STARTED", "EXPEDITION_RESOLVED",
                    "SCOUT_SENT", "SCOUT_REPORT",
                ):
                    continue
                pl = ev.get("payload") or {}
                if isinstance(pl, dict) and str(pl.get("player_id") or "") == pid:
                    out.append({"id": ev.get("id"), "execute_tick": ev.get("execute_tick"), "type": t, "payload": pl})

            # Also return the most recent COMMAND_REJECTED for this player (debug UX).
            # Scan backwards from the end with a small cap to avoid heavy work.
            for line in reversed(lines[max(0, len(lines)-500):]):
                try:
                    ev = json.loads(line)
                except (OSError, UnicodeDecodeError, ValueError):
                    continue
                if not isinstance(ev, dict) or str(ev.get("type") or "") != "COMMAND_REJECTED":
                    continue
                pl = ev.get("payload") or {}
                if isinstance(pl, dict) and str(pl.get("player_id") or "") == pid:
                    last_rejected = {
                        "id": ev.get("id"),
                        "execute_tick": ev.get("execute_tick"),
                        "type": "COMMAND_REJECTED",
                        "payload": pl,
                    }
                    break
            next_cursor = len(lines)
            curs[pid] = int(next_cursor)
            try:
                cur_file.write_text(_canonical_json(curs), encoding="utf-8")
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("events_cursor_write_failed", str(e))
                pass
            self._send_json(200, {"events": out, "cursor": int(cursor), "next_cursor": int(next_cursor), "last_rejected": last_rejected})
            return

        if path.startswith("/api/game/replay/"):
            # UI-friendly replay viewer (battle story).
            # Path form: /api/game/replay/<id> where <id> maps to workdir/replays/<id>.json
            q = parse_qs(u.query or '')
            player_id = (q.get('player_id') or [''])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {'error': 'missing_player_id'})
                    return
            guard = None if self._is_internal_local_bot() else self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {'error': guard})
                return
            rid = path[len('/api/game/replay/'):]
            rid = str(rid or '').strip()
            if not rid:
                self._send_json(400, {'error': 'missing_replay_id'})
                return
            if '..' in rid or '/' in rid or '\\' in rid:
                self._send_json(400, {'error': 'invalid_replay_id'})
                return
            if not rid.endswith('.json'):
                rid = rid + '.json'
            rel = 'replays/' + rid
            wd = Path(self._get_workdir()).resolve()
            rp = (wd / rel).resolve()
            if wd not in rp.parents:
                self._send_json(400, {'error': 'path_escape'})
                return
            if not rp.exists():
                self._send_json(200, {'schema': 'replay_view_v1', 'exists': False, 'error': 'not_found'})
                return
            try:
                data = json.loads(rp.read_text(encoding='utf-8'))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {'error': 'invalid_json', 'detail': str(e)})
                return
            view = build_replay_view_v1(replay=data if isinstance(data, dict) else {})
            self._send_json(200, view)
            return

        if path == "/api/game/replay":
            # Read-only replay fetch. Requires player_id when not in Telegram.
            q = parse_qs(u.query or "")
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = None if self._is_internal_local_bot() else self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return

            rel = (q.get("path") or [""])[0]
            rel = str(rel or "").strip()
            if not rel:
                self._send_json(400, {"error": "missing_path"})
                return

            # very strict path allowlist
            if ".." in rel or rel.startswith("/") or rel.startswith("\\"):
                self._send_json(400, {"error": "invalid_path"})
                return
            if not rel.startswith("replays/") or not rel.endswith(".json"):
                self._send_json(400, {"error": "path_must_be_replays_json"})
                return

            wd = Path(self._get_workdir()).resolve()
            rp = (wd / rel).resolve()
            base = wd
            if base not in rp.parents:
                self._send_json(400, {"error": "path_escape"})
                return
            if not rp.exists():
                # UX: avoid noisy 404s for missing replay files; surface explicit flag.
                self._send_json(200, {"exists": False, "error": "not_found"})
                return
            try:
                raw = rp.read_bytes()
                data = json.loads(raw.decode("utf-8"))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "invalid_json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            try:
                sha = hashlib.sha256(raw).hexdigest()
                if isinstance(data, dict) and "sha256" not in data:
                    data = dict(data)
                    data["sha256"] = sha
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("report_sha256_compute_failed", str(e))
                pass

            self._send_json(200, data)
            return

        if path == "/api/game/dev_balance":
            # DEV-only: view balance config without manual file edits.
            # IMPORTANT: do NOT import os inside do_GET().
            # A local import would make "os" a local variable for the whole function,
            # causing UnboundLocalError in other branches.
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev mode disabled"})
                return

            # Prefer override (outside repo) if present, otherwise fall back to repo SSOT.
            cfg_path = _balance_override_path(require_env=False)
            if not cfg_path.exists():
                cfg_path = _balance_repo_default_path()
            if not cfg_path.exists():
                self._send_json(200, {"path": str(cfg_path), "data": {}})
                return
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "invalid json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"path": str(cfg_path), "data": data})
            return

        if path == "/api/game/dev_balance_profile":
            # DEV-only: load balance profiles A/B/C.
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev mode disabled"})
                return
            q = parse_qs(u.query or "")
            slot = (q.get("slot", [""])[0] or "").strip().upper()
            if slot not in ("A", "B", "C"):
                self._send_json(400, {"error": "slot must be A, B, or C"})
                return
            profiles_dir = _balance_profiles_dir(require_env=False)
            pth = profiles_dir / f"profile_{slot}.json"
            if not pth.exists():
                # Don't 404: UI/PowerShell treat that as a hard failure.
                # Missing profile is a normal "first run" state.
                self._send_json(200, {"slot": slot, "path": str(pth), "exists": False, "data": {}})
                return
            try:
                data = json.loads(pth.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "invalid json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"slot": slot, "path": str(pth), "data": data})
            return

        if path == "/api/game/dev_balance_export":
            # DEV-only: export current balance with world meta (seed/tick/proof).
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev mode disabled"})
                return
            cfg_path = _balance_override_path(require_env=False)
            if not cfg_path.exists():
                cfg_path = _balance_repo_default_path()
            try:
                bal = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "invalid json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            meta: dict[str, Any] = {}
            try:
                q = parse_qs(u.query or "")
                p = (q.get("player_id", [""])[0] or "").strip()
                workdir = self._resolve_workdir(u, player_id=p)
                s = read_status_summary(str(Path(workdir)), player_id=p or "")
                w = s.get("world") if isinstance(s, dict) else {}
                if isinstance(w, dict):
                    meta = {
                        "world_seed": w.get("seed"),
                        "tick": w.get("tick"),
                        "proof_hash": w.get("proof_hash") or w.get("proof") or w.get("proof_hash?"),
                    }
            except (OSError, UnicodeDecodeError, ValueError):
                meta = meta or {}
            self._send_json(200, {"meta": meta, "balance": bal})
            return

        if path == "/api/game/demo_new_player":
            # Demo: New Player 60s flow (non-dev, public endpoint)
            q = parse_qs(u.query or "")
            p = (q.get("player_id") or [""])[0]
            player_id = str(p or "").strip() or "demo_player_new"
            workdir = self._resolve_workdir(u, player_id=player_id)
            try:
                from game.mvp.demo_seed import seed_demo
                from game.client_writer import write_command
                from game.mvp.tick_runner import init_workdir, run_tick

                # Seed demo world
                seed_demo(str(workdir))

                # Initialize if needed
                contract_path = Path(_repo_root()) / "game" / "contracts" / "game_contract_v0.json"
                workdir_path = Path(workdir)
                if not (workdir_path / "world.json").exists():
                    init_workdir(str(workdir), seed=42, season_length_ticks=1000)

                # Read current tick
                world = json.loads((workdir_path / "world.json").read_text(encoding="utf-8"))
                tick = int(world.get("tick") or 0)

                # REGISTER player
                reg_result = write_command(
                    str(workdir),
                    player_id,
                    "REGISTER",
                    {"nickname": "DemoPlayer", "village_name": "DemoVillage", "x": 5, "y": 5},
                    client_request_id=f"demo_reg_{tick}",
                    tick=tick,
                )
                if reg_result.get("status") != "ok":
                    self._send_json(500, {"error": "REGISTER failed", "detail": reg_result})
                    return

                # Apply REGISTER
                run_tick(str(workdir), contract_path=str(contract_path))
                tick += 1

                # Find village_id
                villages = json.loads((workdir_path / "villages.json").read_text(encoding="utf-8"))
                village_id = None
                for vid, v in (villages.get("villages") or {}).items():
                    if isinstance(v, dict) and str(v.get("owner_id") or "") == player_id:
                        village_id = str(vid)
                        break
                if not village_id:
                    self._send_json(500, {"error": "No village found after REGISTER"})
                    return

                # BUILD farm
                build_result = write_command(
                    str(workdir),
                    player_id,
                    "BUILD",
                    {"village_id": village_id, "building": "farm"},
                    client_request_id=f"demo_build_{tick}",
                    tick=tick,
                )
                if build_result.get("status") != "ok":
                    self._send_json(500, {"error": "BUILD failed", "detail": build_result})
                    return

                # Run ticks for BUILD (early break when farm is built)
                for i in range(20):
                    run_tick(str(workdir), contract_path=str(contract_path))
                    tick += 1
                    # Check if farm is built (early break)
                    villages_doc = json.loads((workdir_path / "villages.json").read_text(encoding="utf-8"))
                    v = (villages_doc.get("villages") or {}).get(village_id, {})
                    buildings = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
                    build_queue = v.get("build_queue") if isinstance(v.get("build_queue"), list) else []
                    if int(buildings.get("farm", 0) or 0) >= 1 and len(build_queue) == 0:
                        break

                # TRAIN units
                train_result = write_command(
                    str(workdir),
                    player_id,
                    "TRAIN",
                    {"village_id": village_id, "unit": "militia", "count": 5},
                    client_request_id=f"demo_train_{tick}",
                    tick=tick,
                )
                if train_result.get("status") != "ok":
                    self._send_json(500, {"error": "TRAIN failed", "detail": train_result})
                    return

                # Run ticks for TRAIN (early break when militia >= 5 or train_queue empty)
                for i in range(10):
                    run_tick(str(workdir), contract_path=str(contract_path))
                    tick += 1
                    # Check if training is complete (early break)
                    villages_doc = json.loads((workdir_path / "villages.json").read_text(encoding="utf-8"))
                    v = (villages_doc.get("villages") or {}).get(village_id, {})
                    troops = v.get("troops") if isinstance(v.get("troops"), dict) else {}
                    train_queue = v.get("train_queue") if isinstance(v.get("train_queue"), list) else []
                    militia_count = int(troops.get("militia", 0) or 0)
                    if militia_count >= 5 or len(train_queue) == 0:
                        break

                # ATTACK NPC
                villages_for_attack = json.loads((workdir_path / "villages.json").read_text(encoding="utf-8"))
                npc_village_id = None
                for vid, v in (villages_for_attack.get("villages") or {}).items():
                    if isinstance(v, dict) and str(v.get("owner_id") or "").startswith("npc_"):
                        npc_village_id = str(vid)
                        break

                if not npc_village_id:
                    self._send_json(500, {"error": "No NPC village found for ATTACK"})
                    return

                attack_result = write_command(
                    str(workdir),
                    player_id,
                    "ATTACK",
                    {"from_village_id": village_id, "to_village_id": npc_village_id, "troops": {"militia": 3}},
                    client_request_id=f"demo_attack_{tick}",
                    tick=tick,
                )
                if attack_result.get("status") != "ok":
                    self._send_json(500, {"error": "ATTACK failed", "detail": attack_result})
                    return

                # Run ticks for ATTACK and report (reduce filesystem IO - glob once per 3 ticks)
                battle_reports = []
                reports_dir = workdir_path / "reports"
                for i in range(20):
                    run_tick(str(workdir), contract_path=str(contract_path))
                    tick += 1
                    # Check for battle report (glob only every 3 ticks to reduce IO)
                    if i % 3 == 0 or i == 19:  # Check at start, every 3 ticks, and at end
                        if reports_dir.exists():
                            battle_reports = list(reports_dir.glob("battle_*.json"))
                            if battle_reports:
                                break

                if not battle_reports:
                    self._send_json(500, {"error": "No battle report generated"})
                    return

                # Read report and extract replay
                report_name = battle_reports[0].name
                rep_obj = json.loads((workdir_path / "reports" / report_name).read_text(encoding="utf-8"))
                replay_ref = rep_obj.get("replay_ref") if isinstance(rep_obj, dict) else None
                replay_path = (replay_ref or {}).get("path") if isinstance(replay_ref, dict) else None

                self._send_json(200, {
                    "ok": True,
                    "player_id": player_id,
                    "village_id": village_id,
                    "report_id": report_name,
                    "replay_path": replay_path,
                })
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "demo_new_player failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

        # Alliances endpoints
        if path == "/api/game/alliance/create":
            q = parse_qs(u.query or "")
            p = (q.get("player_id") or [""])[0]
            player_id = str(p or "").strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            workdir = self._resolve_workdir(u, player_id=player_id)
            try:
                body = self._read_json_body()
                try:
                    client_request_id = _get_client_request_id_or_fail(body)
                except ValueError:
                    self._send_json(400, {"error": "missing_client_request_id"})
                    return
                tag = body.get("tag") if isinstance(body, dict) else None
                name = body.get("name") if isinstance(body, dict) else None
                if not tag or not name:
                    self._send_json(400, {"error": "missing_tag_or_name"})
                    return
                from game.mvp.alliances import create_alliance, AllianceError
                result = create_alliance(str(workdir), player_id=player_id, tag=tag, name=name, client_request_id=client_request_id)
                self._send_json(200, result)
            except AllianceError as e:
                self._send_json(400, {"error": e.code, "detail": e.detail})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "alliance_internal", "detail": str(e)})
                return

        if path == "/api/game/alliance/join":
            q = parse_qs(u.query or "")
            p = (q.get("player_id") or [""])[0]
            player_id = str(p or "").strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            workdir = self._resolve_workdir(u, player_id=player_id)
            try:
                body = self._read_json_body()
                try:
                    client_request_id = _get_client_request_id_or_fail(body)
                except ValueError:
                    self._send_json(400, {"error": "missing_client_request_id"})
                    return
                tag = body.get("tag") if isinstance(body, dict) else None
                if not tag:
                    self._send_json(400, {"error": "missing_tag"})
                    return
                from game.mvp.alliances import join_alliance, AllianceError
                result = join_alliance(str(workdir), player_id=player_id, tag=tag, client_request_id=client_request_id)
                self._send_json(200, result)
            except AllianceError as e:
                self._send_json(400, {"error": e.code, "detail": e.detail})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "alliance_internal", "detail": str(e)})
                return

        if path == "/api/game/dev_seed_demo":
            # DEV-only: seed demo world for quick local testing.
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev mode disabled"})
                return
            q = parse_qs(u.query or "")
            p = (q.get("player_id") or [""])[0]
            workdir = self._resolve_workdir(u, player_id=str(p or "").strip())
            try:
                from game.mvp.demo_seed import seed_demo
                seed_demo(str(workdir))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "seed_demo failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"ok": True,
                "dev_mode": (_is_dev_mode() is True), "workdir": str(workdir)})
            return


        if path == "/api/game/report":
            q = parse_qs(u.query)
            report_id = (q.get("report_id") or [""])[0]
            if not report_id:
                self._send_json(400, {"error": "missing_report_id"})
                return
            player_id = (q.get("player_id") or [""])[0]
            try:
                rep = read_report(self._get_workdir(), report_id=report_id)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                # UX: avoid noisy 404s; the UI can treat exists:false as a soft-miss.
                self._send_json(200, {"exists": False, "error": "report_not_found", "report_id": str(report_id), "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            rep = _apply_npc_reward_if_needed(self._get_workdir(), rep)
            # activity: report viewed
            if player_id:
                try:
                    from game.mvp.activity import append_event
                    rtick = int((rep.get("tick") or rep.get("resolve_tick") or 0))
                    append_event(self._get_workdir(), event_type="report_viewed", tick=rtick, player_id=str(player_id), payload={"report_id": str(report_id)})
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("report_viewed_event_failed", str(e))
                    pass
            self._send_json(200, rep)
            return

        if path == "/api/game/build_cost":
            q = parse_qs(u.query)
            building = str((q.get("building") or [""])[0] or "").strip()
            try:
                level_to = int((q.get("level_to") or ["0"])[0])
            except (OSError, UnicodeDecodeError, ValueError):
                level_to = 0
            if not building or level_to <= 0:
                self._send_json(400, {"error": "bad_request", "detail": "building and level_to required"})
                return
            # Duration mirrors the BUILD enqueue logic (base 3+level_to with ruleset build_speed_mult).
            world = self._load_world()
            rs = get_ruleset(world)
            rs_params = (rs.get("params") or {}) if isinstance(rs, dict) else {}
            build_speed_mult = float(rs_params.get("build_speed_mult", 1.0) or 1.0)
            dur = int(build_duration_ticks(int(level_to), build_speed_mult=build_speed_mult))
            cost = _build_costs(building, int(level_to))
            self._send_json(200, {"building": building, "level_to": int(level_to), "cost": cost, "duration_ticks": int(dur)})
            return

        if path == "/api/game/build_preview":
            # UI convenience alias: returns cost + duration for next build.
            q = parse_qs(u.query)
            building = str((q.get("building") or [""])[0] or "").strip()
            try:
                level_to = int((q.get("level_to") or ["0"])[0])
            except (OSError, UnicodeDecodeError, ValueError):
                level_to = 0
            if not building or level_to <= 0:
                self._send_json(400, {"error": "bad_request", "detail": "building and level_to required"})
                return
            world = self._load_world()
            rs = get_ruleset(world)
            rs_params = (rs.get("params") or {}) if isinstance(rs, dict) else {}
            build_speed_mult = float(rs_params.get("build_speed_mult", 1.0) or 1.0)
            dur = int(build_duration_ticks(int(level_to), build_speed_mult=build_speed_mult))
            cost = _build_costs(building, int(level_to))
            self._send_json(200, {"building": building, "level_to": int(level_to), "cost": cost, "duration_ticks": int(dur)})
            return
        # DAO v1 (belief tests): expose proposals + votes as human-inspectable state.
        if path == "/api/game/dao/proposals" or path == "/api/game/dao/tally":
            try:
                from game.mvp import dao_engine_v1 as dao
                from game.mvp.dao_effects_v1 import effects_for_proposal, effects_preview_lines
                wd = Path(self._get_workdir())
                state = dao.load_dao_state(workdir=wd)
                votes = state.get("votes") if isinstance(state, dict) else {}
                if not isinstance(votes, dict):
                    votes = {}
                props = dao.list_proposals(workdir=wd)
                out_items = []
                if isinstance(props, list):
                    for pr in props:
                        if not isinstance(pr, dict):
                            continue
                        pid = str(pr.get("id") or "")
                        pv = votes.get(pid)
                        pv = pv if isinstance(pv, dict) else {}
                        effects = effects_for_proposal(pr)
                        effects_lines = effects_preview_lines(effects)
                        out_items.append({
                            "proposal_id": pid,
                            "created_tick": int(pr.get("created_tick") or 0),
                            "player_id": str(pr.get("player_id") or ""),
                            "title": str(pr.get("title") or ""),
                            "body": str(pr.get("body") or ""),
                            "kind": str(pr.get("kind") or ""),
                            "payload": pr.get("payload") if isinstance(pr.get("payload"), dict) else {},
                            "status": str(pr.get("status") or "open"),
                            "votes": pv,
                            # Backward-friendly + human-friendly.
                            "effect_preview": effects_lines,
                            # New machine-readable structure.
                            "effects": effects,
                        })
                # Belief tests want a deterministic, stable order: by proposal_id.
                out_items.sort(key=lambda x: str(x.get("proposal_id") or ""))
                self._send_json(200, {"ok": True, "proposals": out_items})
                return
            except ValueError as e:
                self._send_json(400, {"ok": False, "error": str(e)})
                return
            except (OSError, UnicodeDecodeError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"ok": False, "error": "dao_internal", "detail": str(e)})
                return

        if path == "/api/game/dao/effective_params":
            """Human-readable view of applied DAO parameter changes."""
            try:
                from game.mvp import dao_engine_v1 as dao
                wd = Path(self._get_workdir())
                eff = dao.effective_params(workdir=wd)
                self._send_json(200, {"ok": True, "schema": "dao_effective_params_v1", **(eff if isinstance(eff, dict) else {})})
                return
            except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError) as e:
                self._send_json(500, {"ok": False, "error": "dao_effective_params_failed", "detail": str(e)})
                return



        # DAO: enactments visibility (player-belief / inspectable governance effects)
        if path == "/api/game/dao/enactments":
            # Returns both pending and enacted params for transparency.
            try:
                from game.mvp.dao_enactments import load_enactments, get_active_params
                wd = Path(self._get_workdir())
                enact = load_enactments(workdir=wd)
                active = get_active_params(workdir=wd)
                self._send_json(200, {
                    "ok": True,
                    "schema": "dao_enactments_view_v1",
                    "active_params": active,
                    "enactments": enact,
                })
            except (OSError, ValueError, TypeError, KeyError) as e:
                self._send_json(500, {"ok": False, "error": "dao_enactments_failed", "detail": str(e)})
            return

        # PvE cadence: expose current registry knobs for human visibility.
        if path == "/api/game/pve/cadence":
            try:
                wd = Path(self._get_workdir())
                reg_dir = wd / "registry"
                out = {"ok": True, "schema": "pve_cadence_v1"}
                # Dungeons
                dpath = reg_dir / "dungeons_v1.json"
                if dpath.exists():
                    out["dungeons"] = json.loads(dpath.read_text(encoding="utf-8"))
                # Expeditions
                epath = reg_dir / "expeditions_v1.json"
                if epath.exists():
                    out["expeditions"] = json.loads(epath.read_text(encoding="utf-8"))
                # NPC
                npath = reg_dir / "npc_camps_v1.json"
                if npath.exists():
                    out["npc_camps"] = json.loads(npath.read_text(encoding="utf-8"))
                self._send_json(200, out)
            except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError) as e:
                self._send_json(500, {"ok": False, "error": "pve_cadence_failed", "detail": str(e)})
            return
        if path == "/api/game/ops/metrics":
            """Expose world_stats + basic activity metrics (read-only)."""
            try:
                wd = Path(self._get_workdir())
                stats_path = wd / "ops" / "world_stats.json"
                stats = {}
                if stats_path.exists():
                    stats = json.loads(stats_path.read_text(encoding="utf-8"))
                if not isinstance(stats, dict):
                    stats = {}
                self._send_json(200, {"ok": True, "schema": "ops_metrics_v1", "world_stats": stats})
                return
            except (OSError, UnicodeDecodeError, ValueError, TypeError) as e:
                self._send_json(500, {"ok": False, "error": "ops_metrics_failed", "detail": str(e)})
                return

        if path == "/api/game/profile":
            q = parse_qs(u.query)
            player_id_q = (q.get("player_id") or [""])[0]

            # Allow explicit player_id in local dev (browser Web UI) and for internal bot.
            if player_id_q and (self._is_internal_local_bot() or self.client_address[0] == "127.0.0.1"):
                player_id = str(player_id_q)
            else:
                # Telegram WebApp: derive from verified initData.
                try:
                    uid = self._get_verified_tg_user_id()
                except ValueError as e:
                    # Distinguish auth failure vs "not registered".
                    if str(e) == "missing_initData":
                        self._send_json(403, {"error": "missing initData"})
                        return
                    self._send_json(403, {"error": "unauthorized"})
                    return
                except (OSError, UnicodeDecodeError, ValueError):
                    self._send_json(403, {"error": "unauthorized"})
                    return
                if uid is None:
                    self._send_json(403, {"error": "unauthorized"})
                    return
                player_id = player_id_from_telegram_user(int(uid))

            # Enforce mapping when not internal bot and not local dev explicit override.
            if not self._is_internal_local_bot() and not (player_id_q and self.client_address[0] == "127.0.0.1"):
                guard = self._tg_guard_player(player_id)
                if guard:
                    self._send_json(403, {"error": guard})
                    return

            players = self._load_json("players.json", {"schema": "players_v1", "players": {}})
            villages = self._load_json("villages.json", {"schema": "villages_v1", "villages": {}})
            pmap = (players.get("players") or {}) if isinstance(players, dict) else {}
            vmap = (villages.get("villages") or {}) if isinstance(villages, dict) else {}
            p = pmap.get(player_id)
            if not p:
                # UX: returning 404 here is semantically correct, but it produces noisy
                # "Failed to load resource" console errors in browsers for the mini‑app.
                # We instead return 200 with an explicit registration flag.
                self._send_json(200, {
                    "player_id": player_id,
                    "registered": False,
                    "has_village": False,
                    "nickname": "",
                    "village_id": "",
                    "x": None,
                    "y": None,
                })
                return
            vid = str(p.get("village_id") or "")
            v = vmap.get(vid) if vid else None
            if not v:
                # Do not crash or spam 500 for inconsistent/migrating workdirs.
                # Treat as "registered but not spawned" from the client POV.
                self._send_json(200, {
                    "player_id": player_id,
                    "registered": True,
                    "has_village": False,
                    "nickname": str(p.get("nickname") or p.get("name") or ""),
                    "village_id": vid,
                    "x": None,
                    "y": None,
                    "warn": "village_missing",
                })
                return
            self._send_json(200, {
                "player_id": player_id,
                "registered": True,
                "name": str(p.get("nickname") or p.get("name") or ""),
                "player_name": str(p.get("nickname") or p.get("name") or ""),
                "nickname": str(p.get("nickname") or p.get("name") or ""),
                "village_id": vid,
                "x": int(v.get("x")),
                "y": int(v.get("y")),
                # Roaming position + travel state (players.json truth).
                # Village x/y above stays for back-compat; px/py is where the
                # player character currently stands (TRAVEL_START moves it).
                "px": int(p.get("x") or 0),
                "py": int(p.get("y") or 0),
                "travel": (p.get("travel") if isinstance(p.get("travel"), dict) else {"active": False}),
            })
            return

        if path == "/api/game/last_action_report":
            q = parse_qs(u.query)
            pid_q = str((q.get("player_id") or [""])[0]).strip()
            if not pid_q:
                self._send_json(400, {"error": "missing_player_id"})
                return
            try:
                _lar_name = _last_action_report_filename(pid_q)
            except ValueError:
                self._send_json(400, {"error": "invalid_player_id"})
                return
            _lar_path = Path(self._get_workdir()) / "reports" / _lar_name
            if not _lar_path.exists():
                self._send_json(404, {"error": "no_action_report", "player_id": pid_q})
                return
            try:
                _lar_raw = json.loads(_lar_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                self._send_json(500, {"error": "report_unreadable"})
                return
            self._send_json(200, _lar_raw)
            return

        if path == "/api/game/me":
            q = parse_qs(u.query or "")
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                tok = self._session_token_header()
                payload = decode_session_token(tok, current_tick=self._current_tick())
                if isinstance(payload, dict):
                    player_id = str(payload.get("player_id") or "")
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            self._send_json(200, self._game_me_like_payload(u, str(player_id)))
            return

        if path == "/api/game/map":
            q = parse_qs(u.query)
            cx = int((q.get("cx") or ["0"])[0])
            cy = int((q.get("cy") or ["0"])[0])
            r = int((q.get("r") or ["10"])[0])
            r = max(1, min(30, r))
            # KROK 54: Get player_id for fog-of-war
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                tok = self._session_token_header()
                payload = decode_session_token(tok, current_tick=self._current_tick())
                if isinstance(payload, dict):
                    player_id = str(payload.get("player_id") or "")

            meta = self._load_json("world_meta.json", {"schema": "world_meta_v1", "world_seed": "1", "next_village_seq": 1, "map_radius": 10})
            seed = str((meta.get("world_seed") or "1") if isinstance(meta, dict) else "1")
            map_radius = int((meta.get("map_radius") or 10) if isinstance(meta, dict) else 10)
            r = min(r, max(1, map_radius))
            occ = self._load_json("occupied_tiles.json", {"schema": "occupancy_v1", "occupied": {}})
            occ_map = (occ.get("occupied") or {}) if isinstance(occ, dict) else {}
            # C6.1: territory ownership projection (tiles.json owners) — distinct from occupied_by
            # (which marks a VILLAGE). Expose owner_id + owned_by_current_player + claimable so the
            # client/audit never has to read tiles.json as a product interface.
            tiles_owned_doc = self._load_json("tiles.json", {"schema": "tiles_v0", "owners": {}})
            owners_map = (tiles_owned_doc.get("owners") or {}) if isinstance(tiles_owned_doc, dict) else {}
            _player_owned: set[str] = set()
            if player_id:
                _player_owned = {str(k) for k, ov in owners_map.items() if str(ov) == str(player_id)}
                try:
                    _vdoc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                    for _vv in ((_vdoc.get("villages") or {}).values() if isinstance(_vdoc, dict) else []):
                        if isinstance(_vv, dict) and str(_vv.get("owner_id") or "") == str(player_id):
                            _player_owned.add(f"{int(_vv.get('x') or 0)},{int(_vv.get('y') or 0)}")
                except (OSError, ValueError, TypeError, KeyError):
                    pass

            # KROK 54: Fog-of-war - get seen/scanned tiles
            seen_set: set[str] = set()
            scanned_set: set[str] = set()
            if player_id:
                players_doc = self._load_json("players.json", {"schema":"players_v0","players":{}})
                if isinstance(players_doc, dict):
                    p = (players_doc.get("players") or {}).get(str(player_id))
                    if isinstance(p, dict):
                        player_doc = p
                        seen = p.get("seen_tiles")
                        if isinstance(seen, list):
                            seen_set = set(str(s) for s in seen if isinstance(s, str))
                        scanned = p.get("scanned_tiles")
                        if isinstance(scanned, list):
                            scanned_set = set(str(s) for s in scanned if isinstance(s, str))
                # If player has no seen tiles, only reveal the center tile
                if not seen_set:
                    seen_set.add(f"{int(cx)},{int(cy)}")

            tiles = []
            for yy in range(cy - r, cy + r + 1):
                for xx in range(cx - r, cx + r + 1):
                    key = f"{xx},{yy}"
                    # KROK 54: Fog-of-war - hide undiscovered tiles
                    if player_id and seen_set and key not in seen_set:
                        tiles.append({"x": int(xx), "y": int(yy), "type": "unknown", "unknown": True})
                        continue
                    t = self._get_tile_world_aware(xx, yy, seed)
                    if isinstance(t, dict):
                        # Belief contract: tiles must have human-parseable 'type'.
                        if not isinstance(t.get("type"), str) or not str(t.get("type") or "").strip():
                            tt = t.get("terrain_type")
                            if isinstance(tt, str) and tt.strip():
                                t["type"] = tt

                    # KROK 54: seen-but-not-scanned tiles should not leak POI details
                    if player_id and key in seen_set and key not in scanned_set:
                        try:
                            if isinstance(t, dict) and isinstance(t.get("poi"), dict):
                                if str(t["poi"].get("type") or "") == "dungeon":
                                    t["poi"] = {"type": "dungeon"}
                        except (OSError, UnicodeDecodeError, ValueError) as e:
                            ops_warn("map_poi_dungeon_parse_failed_2", str(e))
                            pass
                    if key in occ_map:
                        t["occupied_by"] = occ_map.get(key)
                    # C6.1 territory ownership (not village occupancy)
                    if isinstance(t, dict):
                        _own = owners_map.get(key)
                        if _own:
                            t["owner_id"] = _own
                            t["owner_player_id"] = _own
                            t["owned_by_current_player"] = bool(player_id and str(_own) == str(player_id))
                            t["ownership_kind"] = "territory"
                        elif player_id and not t.get("unknown") and key not in occ_map:
                            # claimable = adjacent (Manhattan 1) to a tile/village the player owns
                            _adj = (f"{xx+1},{yy}" in _player_owned or f"{xx-1},{yy}" in _player_owned
                                    or f"{xx},{yy+1}" in _player_owned or f"{xx},{yy-1}" in _player_owned)
                            if _adj:
                                t["claimable"] = True
                    tiles.append(t)

            self._send_json(200, {"cx": cx, "cy": cy, "r": r, "tiles": tiles, "map_radius": map_radius})
            return

        if path == "/api/ops/support_bundle/download":
            # Read-only download surface for previously created bundles under <workdir>/out.
            want_key = os.environ.get("AURION_OPS_API_KEY", "").strip()
            public_mode = (os.environ.get("AURION_PUBLIC_MODE", "").strip().lower() in ("1","true","yes","on"))
            if public_mode and not want_key:
                self._send_json(503, {"error": "ops_key_not_configured"})
                return
            if want_key:
                got_key = (self.headers.get("X-Aurion-API-Key") or "").strip()
                if got_key != want_key:
                    self._send_json(403, {"error": "ops_auth_required"})
                    return
            try:
                q = parse_qs(u.query)
                name = str((q.get("name") or [""])[0] or "").strip()
            except (OSError, UnicodeDecodeError, ValueError, TypeError):
                name = ""
            if not name or "/" in name or "\\" in name or ".." in name:
                self._send_json(400, {"error": "bad_name"})
                return
            out_dir = Path(self._get_workdir()).resolve() / "out"
            target = (out_dir / name).resolve()
            try:
                target.relative_to(out_dir)
            except (OSError, ValueError):
                self._send_json(400, {"error": "bad_name"})
                return
            if not target.exists() or not target.is_file():
                self._send_json(404, {"error": "not_found"})
                return
            try:
                data = target.read_bytes()
            except OSError:
                self._send_json(500, {"error": "read_failed"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/api/ops/events_since":
            # Read-only ops surface. Optional auth: if AURION_OPS_API_KEY is set, require
            # X-Aurion-API-Key (same gate as /api/ops/outbox_since). Without this the ops
            # event stream is publicly readable on the hosted surface.
            want_key = os.environ.get("AURION_OPS_API_KEY", "").strip()
            if want_key:
                got_key = (self.headers.get("X-Aurion-API-Key") or "").strip()
                if got_key != want_key:
                    self._send_json(403, {"error": "ops_auth_required"})
                    return
            try:
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                cursor_raw = q.get("cursor", "0")
                limit_raw = q.get("limit", "200")
                cursor = int(cursor_raw)
                limit = int(limit_raw)
                if cursor < 0:
                    cursor = 0
                if limit <= 0:
                    limit = 1
                if limit > 500:
                    limit = 500

                events_path = Path(self._get_workdir()) / "events.jsonl"
                events = []
                if events_path.exists() and events_path.is_file():
                    for line in events_path.read_text(encoding="utf-8").splitlines():
                        s = line.strip()
                        if not s:
                            continue
                        events.append(json.loads(s))

                raw_chunk = events[cursor : cursor + limit]
                chunk = []
                base_seq = int(cursor)
                for i, ev in enumerate(raw_chunk):
                    if isinstance(ev, dict):
                        e2 = dict(ev)
                        # Stable cursor contract: cursor is the next __seq to return.
                        e2["__seq"] = int(base_seq + i)
                        chunk.append(e2)
                    else:
                        chunk.append({"__seq": int(base_seq + i), "event": ev})

                next_cursor = int(cursor + len(raw_chunk))
                has_more = bool(next_cursor < len(events))

                self._send_json(200, {
                    "schema": "ops_events_since_v1",
                    "cursor": int(cursor),
                    "next_cursor": int(next_cursor),
                    "has_more": bool(has_more),
                    "events": chunk,
                })
            except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
                self._send_json(500, {"error": "ops_events_since_failed", "detail": str(e)})
            return



        if path == "/api/ops/outbox_since":
            # Read-only ops surface.
            # Optional auth: if AURION_OPS_API_KEY is set, require X-Aurion-API-Key.
            want_key = os.environ.get("AURION_OPS_API_KEY", "").strip()
            if want_key:
                got_key = (self.headers.get("X-Aurion-API-Key") or "").strip()
                if got_key != want_key:
                    self._send_json(403, {"error": "ops_auth_required"})
                    return
            try:
                q = parse_qs(u.query)
                cursor = int((q.get("cursor") or ["0"])[0])
                limit = int((q.get("limit") or ["50"])[0])
                if cursor < 0:
                    cursor = 0
                if limit <= 0:
                    limit = 1
                if limit > 500:
                    limit = 500

                workdir = self._get_workdir()
                events_path = Path(workdir) / "events.jsonl"
                events: list[dict] = []
                if events_path.exists() and events_path.is_file():
                    for line in events_path.read_text(encoding="utf-8").splitlines():
                        st = line.strip()
                        if not st:
                            continue
                        ev = json.loads(st)
                        if isinstance(ev, dict):
                            events.append(ev)

                allowed_prefixes = [
                    "ORDER_",
                    "PAYMENT_",
                    "DELIVERY_",
                    "TRAVEL_",
                    "EXPEDITION_",
                    "DUNGEON_",
                    "SCOUT_",
                    "RAID_",
                    "ATTACK_",
                    "ALLIANCE_",
                ]

                filtered: list[dict] = []
                for ev in events:
                    et = ev.get("type")
                    if not isinstance(et, str):
                        continue
                    allow = False
                    for pfx in allowed_prefixes:
                        if et.startswith(pfx):
                            allow = True
                            break
                    if allow:
                        filtered.append(ev)

                raw = filtered[cursor: cursor + limit]
                chunk: list[dict] = []
                base_seq = int(cursor)
                for i, ev in enumerate(raw):
                    e2 = dict(ev)
                    e2["__seq"] = int(base_seq + i)
                    payload_bytes = canonical_dumps(e2).encode("utf-8")
                    e2["__sig"] = hashlib.sha256(payload_bytes).hexdigest()
                    chunk.append(e2)

                next_cursor = int(cursor + len(raw))
                has_more = bool(next_cursor < len(filtered))

                self._send_json(200, {
                    "ok": True,
                    "schema": "ops_outbox_since_v1",
                    "cursor": int(cursor),
                    "next_cursor": int(next_cursor),
                    "has_more": bool(has_more),
                    "events_total": int(len(filtered)),
                    "events": chunk,
                })
            except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
                self._send_json(500, {"error": "ops_outbox_since_failed", "detail": str(e)})
            return

        if path == "/api/game/village/state":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = None if self._is_internal_local_bot() else self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return

            village_id = (q.get("village_id") or [""])[0]
            if not village_id:
                self._send_json(400, {"error": "missing_village_id"})
                return

            try:
                world = self._load_json("world.json", {"schema": "world_v0", "tick": 0, "seed": 1})
                tick = int(world.get("tick") or 0)
                vdoc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                vmap = vdoc.get("villages") if isinstance(vdoc, dict) else None
                if not isinstance(vmap, dict) or village_id not in vmap:
                    self._send_json(404, {"ok": False, "error": "no_village", "tick": tick})
                    return
                v = vmap.get(village_id)
                if not isinstance(v, dict):
                    self._send_json(404, {"ok": False, "error": "no_village", "tick": tick})
                    return
                if str(v.get("owner_id") or "") != str(player_id):
                    self._send_json(403, {"ok": False, "error": "village_not_owned", "tick": tick})
                    return

                buildings = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
                upgrade = v.get("upgrade") if isinstance(v.get("upgrade"), dict) else {"active": False}

                self._send_json(200, {
                    "ok": True,
                    "schema": "village_state_v1",
                    "tick": int(tick),
                    "player_id": str(player_id),
                    "village_id": str(village_id),
                    "buildings": buildings,
                    "upgrade": upgrade,
                })
            except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
                self._send_json(500, {"error": "village_state_failed", "detail": str(e)})
            return

        if path == "/api/game/map/tile_explain":
            q = parse_qs(u.query)
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = None if self._is_internal_local_bot() else self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            try:
                x = int((q.get("x") or ["0"])[0])
                y = int((q.get("y") or ["0"])[0])
            except (OSError, UnicodeDecodeError, ValueError):
                self._send_json(400, {"error": "invalid_coords"})
                return
            try:
                wd = Path(self._get_workdir())
                world = self._load_json("world.json", {"schema": "world_v0", "tick": 0, "seed": 1})
                tick = int(world.get("tick") or 0)
                seed = int(world.get("seed") or 1)
                
                # Get tile (get_tile imported at top-level, signature: get_tile(x, y, world_seed))
                tile = self._get_tile_world_aware(x, y, seed, workdir=wd)
                if not isinstance(tile, dict):
                    self._send_json(200, {
                        "ok": False,
                        "schema": "tile_explain_v1",
                        "tick": tick,
                        "x": x,
                        "y": y,
                        "seen": False,
                        "scanned": False,
                        "poi": None,
                        "notes": ["invalid_tile"],
                        "actions": []
                    })
                    return
                
                # Check fog-of-war
                seen = False
                scanned = False
                player_xy = {"x": 0, "y": 0}
                travel_state = {"active": False, "to": None, "arrive_tick": 0}
                expedition_state = {"active": False, "session_id": None, "node_id": None, "choices": [], "choice_taken": None}
                research_state = {"active": None, "completed": [], "completed_unclaimed": []}
                village_id = None
                village_state_hint = None
                village_upgrade_options = None
                village_owner_id = None
                village = None

                expedition_node = None
                players_doc = self._load_json("players.json", {"schema":"players_v0","players":{}})
                if isinstance(players_doc, dict):
                    p = (players_doc.get("players") or {}).get(str(player_id))
                    if isinstance(p, dict):
                        player_doc = p
                        try:
                            player_xy = {"x": int(p.get("x") or 0), "y": int(p.get("y") or 0)}
                        except (OSError, ValueError, TypeError):
                            player_xy = {"x": 0, "y": 0}
                        tr = p.get("travel")
                        if isinstance(tr, dict):
                            try:
                                active = bool(tr.get("active"))
                                to = tr.get("to") if isinstance(tr.get("to"), dict) else None
                                arrive_tick = int(tr.get("arrive_tick") or 0)
                                to_xy = None
                                if isinstance(to, dict):
                                    to_xy = {"x": int(to.get("x") or 0), "y": int(to.get("y") or 0)}
                                travel_state = {"active": bool(active), "to": to_xy, "arrive_tick": int(arrive_tick)}
                            except (OSError, ValueError, TypeError):
                                travel_state = {"active": False, "to": None, "arrive_tick": 0}
                        ex = p.get("expedition")
                        if isinstance(ex, dict):
                            try:
                                ex_active = bool(ex.get("active"))
                                ex_session_id = ex.get("session_id") if isinstance(ex.get("session_id"), str) else None
                                ex_node_id = ex.get("node_id") if isinstance(ex.get("node_id"), str) else None
                                ex_choices = ex.get("choices") if isinstance(ex.get("choices"), list) else []
                                ex_choices = [str(c) for c in ex_choices if isinstance(c, str)]
                                ex_choice_taken = ex.get("choice_taken") if isinstance(ex.get("choice_taken"), str) else None
                                expedition_state = {
                                    "active": bool(ex_active),
                                    "session_id": ex_session_id,
                                    "node_id": ex_node_id,
                                    "choices": ex_choices,
                                    "choice_taken": ex_choice_taken,
                                }
                            except (OSError, ValueError, TypeError):
                                expedition_state = {"active": False, "session_id": None, "node_id": None, "choices": [], "choice_taken": None}
                    # Research state (player-facing progress loop)
                    try:
                        rdoc = self._load_json("research.json", {"schema": "research_v1", "items": {}})
                        items = rdoc.get("items") if isinstance(rdoc, dict) else None
                        st = items.get(str(player_id)) if isinstance(items, dict) else None
                        if isinstance(st, dict):
                            active_r = st.get("active") if isinstance(st.get("active"), dict) else None
                            comp = st.get("completed") if isinstance(st.get("completed"), list) else []
                            comp = [str(x) for x in comp if isinstance(x, str)]
                            claimed = st.get("claimed") if isinstance(st.get("claimed"), list) else []
                            claimed = [str(x) for x in claimed if isinstance(x, str)]
                            unclaimed = [x for x in comp if x and x not in set(claimed)]
                            research_state = {
                                "active": active_r,
                                "completed": comp,
                                "completed_unclaimed": sorted(unclaimed),
                            }
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                        research_state = {"active": None, "completed": [], "completed_unclaimed": []}
                    seen_tiles = p.get("seen_tiles")
                    if isinstance(seen_tiles, list):
                        key = f"{x},{y}"
                        seen = key in [str(s) for s in seen_tiles if isinstance(s, str)]
                    scanned_tiles = p.get("scanned_tiles")
                    if isinstance(scanned_tiles, list):
                        key = f"{x},{y}"
                        scanned = key in [str(s) for s in scanned_tiles if isinstance(s, str)]
                
                poi = tile.get("poi") if isinstance(tile, dict) else None
                poi_data = None
                if poi and isinstance(poi, dict):
                    poi_type = str(poi.get("type") or "")
                    poi_data = {"type": poi_type}
                    if poi_type == "dungeon":
                        tier = int(poi.get("tier") or 1)
                        poi_data["tier"] = tier
                

                # Village (SSOT) hint: resolve a village at (x,y) from villages.json.
                # Fail-closed: only expose village_id/hint if the tile is at_tile OR scanned.
                # This prevents village leaks through tile_explain when fog-of-war is active.
                try:
                    at_tile = (int(player_xy.get("x") or 0) == int(x)) and (int(player_xy.get("y") or 0) == int(y))
                except (OSError, ValueError, TypeError):
                    at_tile = False
                if bool(at_tile) or bool(scanned):
                    try:
                        vdoc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                        vmap = vdoc.get("villages") if isinstance(vdoc, dict) else None
                        if isinstance(vmap, dict):
                            for vid in sorted([k for k in vmap.keys() if isinstance(k, str)]):
                                v = vmap.get(vid)
                                if not isinstance(v, dict):
                                    continue
                                try:
                                    vx = int(v.get("x") or 0)
                                    vy = int(v.get("y") or 0)
                                except (OSError, ValueError, TypeError):
                                    continue
                                if vx == int(x) and vy == int(y):
                                    village_id = str(vid)
                                    village_owner_id = str(v.get("owner_id") or "")
                                    village = v

                                    bld = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
                                    bld2 = {}
                                    for bk in sorted([k for k in bld.keys() if isinstance(k, str)]):
                                        try:
                                            bld2[bk] = int(bld.get(bk) or 0)
                                        except (OSError, ValueError, TypeError):
                                            bld2[bk] = 0
                                    up = v.get("upgrade") if isinstance(v.get("upgrade"), dict) else None
                                    up_hint = None
                                    build_hint = None
                                    bq = v.get("build_queue")
                                    if isinstance(bq, list) and bq and isinstance(bq[0], dict):
                                        head = bq[0]
                                        build_hint = {
                                            "schema": "build_hint_v1",
                                            "active": {
                                                "active": True,
                                                "job_id": str(head.get("job_id") or ""),
                                                "building": str(head.get("building") or ""),
                                                "to_level": int(head.get("to_level") or 0),
                                                "finish_tick": int(head.get("finish_tick") or 0),
                                                "tx_id": str(head.get("tx_id") or ""),
                                            },
                                            "queue": [
                                                {
                                                    "job_id": str(it.get("job_id") or ""),
                                                    "building": str(it.get("building") or ""),
                                                    "to_level": int(it.get("to_level") or 0),
                                                    "finish_tick": int(it.get("finish_tick") or 0),
                                                    "tx_id": str(it.get("tx_id") or ""),
                                                }
                                                for it in bq[1:]
                                                if isinstance(it, dict)
                                            ],
                                        }
                                    if isinstance(up, dict):
                                        up_hint = {
                                            "active": bool(up.get("active")),
                                            "building_id": str(up.get("building_id") or "") if isinstance(up.get("building_id"), str) else "",
                                            "to_level": int(up.get("to_level") or 0),
                                            "finish_tick": int(up.get("finish_tick") or 0),
                                            "start_tick": int(up.get("start_tick") or 0),
                                            "tx_id": str(up.get("tx_id") or "") if isinstance(up.get("tx_id"), str) else "",
                                            "job_id": str(up.get("job_id") or "") if isinstance(up.get("job_id"), str) else "",
                                        }
                                    village_state_hint = {
                                        "schema": "village_state_hint_v1",
                                        "village_id": village_id,
                                        "tick": int(tick),
                                        "buildings": bld2,
                                        "upgrade": up_hint,
                                        "build": build_hint,
                                    }
                                    if bool(at_tile) and (str(village_owner_id) == str(player_id)) and isinstance(village, dict):
                                        try:
                                            snap = compute_production(
                                                village,
                                                player_doc if isinstance(player_doc, dict) else {},
                                                {"production_multiplier": 1.0},
                                                get_tile=lambda xx, yy: self._get_tile_world_aware(xx, yy, seed, workdir=wd),
                                                world_seed=int(seed),
                                                tick_rate=1,
                                                storage_bonus=float(village.get("storage_bonus") or 0.0),
                                                region_bonus_per_owned_tile=0,
                                                max_region_bonus=0,
                                                owned_tiles=0,
                                                faction_bonuses=None,
                                            )
                                            cur = village.get("resources") if isinstance(village.get("resources"), dict) else {}
                                            current = {
                                                "wood": int(cur.get("wood") or 0),
                                                "clay": int(cur.get("clay") or 0),
                                                "iron": int(cur.get("iron") or 0),
                                                "food": int(cur.get("food") or 0),
                                            }
                                            per_tick = snap.get("per_tick") if isinstance(snap, dict) else {}
                                            caps = snap.get("caps") if isinstance(snap, dict) else {}
                                            prod_hint = {
                                                "schema": "production_hint_v2",
                                                "per_tick": {
                                                    "wood": int(per_tick.get("wood") or 0),
                                                    "clay": int(per_tick.get("clay") or 0),
                                                    "iron": int(per_tick.get("iron") or 0),
                                                    "food": int(per_tick.get("food") or 0),
                                                },
                                                "caps": {
                                                    "wood": int(caps.get("wood") or 0),
                                                    "clay": int(caps.get("clay") or 0),
                                                    "iron": int(caps.get("iron") or 0),
                                                    "food": int(caps.get("food") or 0),
                                                },
                                                "current": current,
                                            }
                                            # Explanation (fail-closed to "no breakdown"; production hint stays valid).
                                            try:
                                                bd = compute_production_breakdown(
                                                    village,
                                                    player_doc if isinstance(player_doc, dict) else {},
                                                    {"production_multiplier": 1.0},
                                                    get_tile=lambda xx, yy: self._get_tile_world_aware(xx, yy, seed, workdir=wd),
                                                    world_seed=int(seed),
                                                    tick_rate=1,
                                                    storage_bonus=float(village.get("storage_bonus") or 0.0),
                                                    region_bonus_per_owned_tile=0,
                                                    max_region_bonus=0,
                                                    owned_tiles=0,
                                                    faction_bonuses=None,
                                                )
                                                if isinstance(bd, dict):
                                                    prod_hint["breakdown"] = {
                                                        "base_per_tick": bd.get("base_per_tick"),
                                                        "mods": bd.get("mods"),
                                                    }
                                                    # Optional report: only when explicitly enabled.
                                                    try:
                                                        if str(os.environ.get("AURION_WRITE_PROD_BREAKDOWN", "0")) == "1":
                                                            wd = Path(str(self._cfg.workdir))
                                                            rep = {
                                                                "schema": "production_breakdown_v1",
                                                                "tick": int(tick),
                                                                "player_id": str(player_id),
                                                                "village_id": str(village_id),
                                                                "hint": prod_hint,
                                                            }
                                                            _save_json_file(
                                                                wd / "reports" / f"production_breakdown_v1_tick_{int(tick)}_village_{str(village_id)}.json",
                                                                rep,
                                                            )
                                                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                                                        # Report is best-effort; never breaks hint.
                                                        pass
                                            except (ProductionContractError, OSError, ValueError, TypeError):
                                                # Explicit fail-closed: omit breakdown.
                                                pass
                                            village_state_hint["production"] = prod_hint
                                        except (ProductionContractError, OSError, ValueError, TypeError):
                                            # Fail-closed: do not surface production on any compute error.
                                            pass
                                    break
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                        village_id = village_id
                        village_state_hint = village_state_hint
                                # Village upgrade options (Travian feel): only when player is at tile AND owns the village.
                # Fail-closed: if contract/catalog is incomplete or invalid, options are blocked with a reason.
                if bool(at_tile) and bool(village_id) and str(village_owner_id or "") == str(player_id):
                    try:
                        # Load building catalog
                        repo_root = Path(__file__).resolve().parents[2]
                        cat_path = repo_root / "game" / "content" / "villages" / "buildings_v1.json"
                        contract_path = repo_root / "game" / "contracts" / "game_contract_v0.json"
                        cat_doc = json.loads(cat_path.read_text(encoding="utf-8")) if cat_path.exists() else {}
                        ctr_doc = json.loads(contract_path.read_text(encoding="utf-8")) if contract_path.exists() else {}
                        bmap = cat_doc.get("buildings") if isinstance(cat_doc, dict) else None
                        vr = ctr_doc.get("village_rules") if isinstance(ctr_doc, dict) else None
                        if isinstance(bmap, dict) and isinstance(vr, dict) and isinstance(village_state_hint, dict):
                            costs_all = vr.get("upgrade_cost_by_building_level")
                            durs_all = vr.get("upgrade_duration_ticks_by_building_level")
                            max_contract = int(vr.get("max_building_level") or 0)
                            if max_contract <= 0:
                                max_contract = 0
                            hint_bld = village_state_hint.get("buildings") if isinstance(village_state_hint.get("buildings"), dict) else {}
                            uph = village_state_hint.get("upgrade") if isinstance(village_state_hint.get("upgrade"), dict) else None
                            busy = bool(uph.get("active")) if isinstance(uph, dict) else False
                            vdoc2 = self._load_json("villages.json", {"schema":"villages_v0","villages":{}})
                            vmap2 = vdoc2.get("villages") if isinstance(vdoc2, dict) else None
                            vrec2 = vmap2.get(str(village_id)) if isinstance(vmap2, dict) else None
                            vres = vrec2.get("resources") if isinstance(vrec2, dict) and isinstance(vrec2.get("resources"), dict) else {}
                            opts = []
                            for bid in sorted([k for k in bmap.keys() if isinstance(k, str)]):
                                spec = bmap.get(bid)
                                if not isinstance(spec, dict):
                                    continue
                                try:
                                    from_level = int(hint_bld.get(bid) or 0)
                                except (OSError, ValueError, TypeError):
                                    from_level = 0
                                to_level = int(from_level) + 1
                                # max level from spec, fallback contract
                                max_spec = spec.get("max_level")
                                if max_spec is None:
                                    max_spec = spec.get("maxLevel")
                                try:
                                    max_lvl = int(max_spec or 0)
                                except (OSError, ValueError, TypeError):
                                    max_lvl = 0
                                if max_lvl <= 0 and max_contract > 0:
                                    max_lvl = int(max_contract)
                                allowed = True
                                blocked = None
                                duration_ticks = None
                                cost = None
                                if busy:
                                    allowed = False
                                    blocked = "village_upgrade_already_in_progress"
                                elif max_lvl > 0 and int(to_level) > int(max_lvl):
                                    allowed = False
                                    blocked = "building_max_level_reached"
                                else:
                                    # contract-driven duration
                                    if isinstance(durs_all, dict):
                                        bb = durs_all.get(str(bid))
                                        if isinstance(bb, dict):
                                            try:
                                                duration_ticks = int(bb.get(str(int(to_level))) or 0)
                                            except (OSError, ValueError, TypeError):
                                                duration_ticks = 0
                                    if not duration_ticks or int(duration_ticks) <= 0:
                                        try:
                                            duration_ticks = int(vr.get("default_upgrade_duration_ticks") or 0)
                                        except (OSError, ValueError, TypeError):
                                            duration_ticks = 0
                                    if not duration_ticks or int(duration_ticks) <= 0:
                                        allowed = False
                                        blocked = "village_upgrade_contract_invalid"

                                    if isinstance(costs_all, dict):
                                        bc = costs_all.get(str(bid))
                                        if isinstance(bc, dict):
                                            cc = bc.get(str(int(to_level)))
                                            if isinstance(cc, dict):
                                                cost = {}
                                                okc = True
                                                for rk in ("wood","clay","iron","food"):
                                                    if rk in cc:
                                                        try:
                                                            vv = int(cc.get(rk) or 0)
                                                        except (OSError, ValueError, TypeError):
                                                            okc = False
                                                            vv = 0
                                                        if vv < 0:
                                                            okc = False
                                                        cost[rk] = int(vv)
                                                    else:
                                                        cost[rk] = 0
                                                if not okc:
                                                    cost = None
                                    if cost is None:
                                        allowed = False
                                        blocked = "village_upgrade_contract_invalid"
                                    if allowed and isinstance(cost, dict):
                                        # affordability
                                        for rk in ("wood","clay","iron","food"):
                                            try:
                                                have = int(vres.get(rk) or 0)
                                            except (OSError, ValueError, TypeError):
                                                have = 0
                                            need = int(cost.get(rk) or 0)
                                            if have < need:
                                                allowed = False
                                                blocked = "not_enough_resources"
                                                break

                                opts.append({
                                    "building_id": str(bid),
                                    "from_level": int(from_level),
                                    "to_level": int(to_level),
                                    "duration_ticks": int(duration_ticks or 0),
                                    "cost": cost if isinstance(cost, dict) else {"wood":0,"clay":0,"iron":0,"food":0},
                                    "allowed": bool(allowed),
                                    "blocked_reason": blocked,
                                })
                            village_upgrade_options = {
                                "schema": "village_upgrade_options_v1",
                                "tick": int(tick),
                                "village_id": str(village_id),
                                "options": opts,
                            }
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                        village_upgrade_options = None

                # v351: research surface (no-leak: only owned village tile + at_tile)
                if bool(village_id) and bool(at_tile) and (village is not None) and (str(village.get("owner_id") or "") == str(player_id)):
                    try:
                        p = (repo_root / "game" / "content" / "research" / "tech_v1.json")
                        tc = json.loads(p.read_text(encoding="utf-8"))
                        tech = tc.get("tech") if isinstance(tc, dict) else {}
                        if not isinstance(tech, dict):
                            tech = {}

                        completed = research_state.get("completed")
                        if not isinstance(completed, list):
                            completed = []
                        completed = [x for x in completed if isinstance(x, str) and x]

                        vrs = village.get("research") if isinstance(village, dict) else None
                        if isinstance(vrs, dict) and vrs.get("schema") == "research_state_v1":
                            research_busy = bool(vrs.get("active"))
                            active_key = str(vrs.get("research_key") or "") if research_busy else ""
                            finish_tick = int(vrs.get("finish_tick") or 0) if research_busy else 0
                        else:
                            research_busy = False
                            active_key = ""
                            finish_tick = 0

                        ropts = []
                        for rk in sorted(tech.keys()):
                            tdoc = tech.get(rk)
                            if not isinstance(tdoc, dict):
                                continue
                            duration = tdoc.get("duration_ticks")
                            if not isinstance(duration, int) or int(duration) <= 0:
                                duration = 0

                            prereqs_ok = True
                            prereqs = tdoc.get("prereqs")
                            if isinstance(prereqs, list):
                                for pr in prereqs:
                                    if not isinstance(pr, str) or not pr or pr not in completed:
                                        prereqs_ok = False
                                        break

                            already = str(rk) in completed
                            can_start = (not research_busy) and (not already) and prereqs_ok and (duration > 0)
                            reasons = []
                            if research_busy:
                                reasons.append("research_busy")
                            if already:
                                reasons.append("research_already_completed")
                            if not prereqs_ok:
                                reasons.append("research_prereq_missing")
                            if duration <= 0:
                                reasons.append("research_contract_invalid")
                            reasons = sorted(set([r for r in reasons if isinstance(r, str) and r]))

                            cost = tdoc.get("cost")
                            if not isinstance(cost, dict):
                                cost = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
                            ropts.append({
                                "research_key": str(rk),
                                "duration_ticks": int(duration),
                                "cost": dict(cost),
                                "can_start": bool(can_start),
                                "reasons": reasons,
                            })

                        if isinstance(village_state_hint, dict):
                            village_state_hint["research"] = {
                                "schema": "research_hint_v1",
                                "tick": int(tick),
                                "village_id": str(village_id),
                                "active": bool(research_busy),
                                "active_research_key": str(active_key),
                                "finish_tick": int(finish_tick),
                                "options": ropts,
                            }
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        # fail-closed: omit surface rather than leaking
                        pass

                    # v352: Village alchemy hint (only on owned village tile + at_tile)
                    try:
                        repo_root = Path(__file__).resolve().parents[2]
                        al_p = repo_root / "game" / "content" / "villages" / "alchemy_recipes_v1.json"
                        al_doc = json.loads(al_p.read_text(encoding="utf-8"))
                        if isinstance(al_doc, dict) and str(al_doc.get("schema") or "") == "village_alchemy_recipes_v1":
                            recipes = al_doc.get("recipes") if isinstance(al_doc.get("recipes"), list) else []
                            by_id = {}
                            for r in recipes:
                                if not isinstance(r, dict):
                                    continue
                                rid = str(r.get("recipe_id") or "")
                                if rid:
                                    by_id[rid] = r

                            vres = village.get("resources") if isinstance(village, dict) else {}
                            if not isinstance(vres, dict):
                                vres = {}
                            v_al = village.get("alchemy") if isinstance(village, dict) else None
                            busy = bool(isinstance(v_al, dict) and v_al.get("active"))

                            aopts = []
                            for rid in sorted(by_id.keys()):
                                r = by_id.get(rid)
                                cost = r.get("cost") if isinstance(r, dict) else {}
                                duration = r.get("duration_ticks") if isinstance(r, dict) else 0
                                reasons = []
                                if busy:
                                    reasons.append("alchemy_busy")
                                if not isinstance(cost, dict) or not isinstance(duration, int):
                                    reasons.append("alchemy_payload_invalid")
                                    cost = cost if isinstance(cost, dict) else {}
                                    duration = int(duration) if isinstance(duration, int) else 0
                                if not reasons:
                                    for k, need in sorted(cost.items()):
                                        if not isinstance(k, str) or not isinstance(need, int) or int(need) < 0:
                                            reasons.append("alchemy_payload_invalid")
                                            break
                                        have = int(vres.get(k, 0) or 0)
                                        if have < int(need):
                                            reasons.append("alchemy_insufficient_resources")
                                            break
                                reasons = sorted(set([x for x in reasons if isinstance(x, str) and x]))

                                aopts.append({
                                    "recipe_id": str(rid),
                                    "cost": {str(k): int(v) for k, v in (cost.items() if isinstance(cost, dict) else []) if isinstance(k, str) and isinstance(v, int)},
                                    "duration_ticks": int(duration) if isinstance(duration, int) else 0,
                                    "can_start": bool(not reasons),
                                    "reasons": reasons,
                                })

                            if isinstance(village_state_hint, dict):
                                village_state_hint["alchemy"] = {
                                    "schema": "alchemy_hint_v1",
                                    "tick": int(tick),
                                    "options": aopts,
                                    "active": None if not busy else dict(v_al),
                                }
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        # fail-closed: omit surface rather than leaking
                        pass

                # v358: Unified Village Panel (SSOT) on owned village tile + at_tile.
                # Fail-closed for section-level issues; fail-fast for contract violations.
                if bool(village_id) and bool(at_tile) and (village is not None) and (str(village.get("owner_id") or "") == str(player_id)):
                    try:
                        repo_root = Path(__file__).resolve().parents[2]
                        legacy_build_enabled = _legacy_build_enabled_for_panel(world=world if isinstance(world, dict) else {})
                        panel = build_village_panel_v2(
                            repo_root=repo_root,
                            work_root=wd,
                            tick=int(tick),
                            player_id=str(player_id),
                            village_id=str(village_id),
                            village=village if isinstance(village, dict) else {},
                            village_state_hint=village_state_hint if isinstance(village_state_hint, dict) else {},
                            village_upgrade_options=village_upgrade_options if isinstance(village_upgrade_options, dict) else None,
                            legacy_build_enabled=bool(legacy_build_enabled),
                        )
                        if isinstance(village_state_hint, dict):
                            village_state_hint["village_panel"] = panel
                    except VillagePanelSectionError:
                        # Missing inputs for panel (e.g., production hint) -> omit panel.
                        pass

# Resolve expedition node content (for UI display)
                if bool(expedition_state.get("active")) and isinstance(expedition_state.get("node_id"), str):
                    try:
                        ex_path = wd / "game" / "content" / "expeditions" / "expeditions_v1.json"
                        if ex_path.exists():
                            ex_doc = json.loads(ex_path.read_text(encoding="utf-8"))
                            if isinstance(ex_doc, dict) and str(ex_doc.get("schema") or "") == "expeditions_v1":
                                nodes = ex_doc.get("nodes")
                                if isinstance(nodes, dict):
                                    node = nodes.get(str(expedition_state.get("node_id")))
                                    if isinstance(node, dict):
                                        node_text = node.get("text") if isinstance(node.get("text"), str) else ""
                                        node_choices = {}
                                        ch = node.get("choices")
                                        if isinstance(ch, dict):
                                            for ck in sorted([k for k in ch.keys() if isinstance(k, str)]):
                                                cv = ch.get(ck)
                                                if isinstance(cv, dict):
                                                    ctext = cv.get("text") if isinstance(cv.get("text"), str) else ck
                                                    node_choices[ck] = {"text": ctext}
                                        expedition_node = {"node_id": str(expedition_state.get("node_id")), "text": node_text, "choices": node_choices}
                    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, KeyError) as e:
                        _ = e
                        expedition_node = None

                # If expedition just resolved (choice_taken present), load last choice report for UI feedback.
                expedition_result = None
                try:
                    if (not bool(expedition_state.get('active'))) and isinstance(expedition_state.get('session_id'), str) and isinstance(expedition_state.get('choice_taken'), str):
                        sid = str(expedition_state.get('session_id'))
                        ch = str(expedition_state.get('choice_taken'))
                        rep_p = wd / 'reports' / f"expedition_choice_{sid}_{ch}.json"
                        if rep_p.exists():
                            rep = json.loads(rep_p.read_text(encoding='utf-8'))
                            if isinstance(rep, dict) and str(rep.get('schema') or '') == 'expedition_report_v1':
                                expedition_result = {
                                    'schema': 'resolved_summary_v1',
                                    'kind': str(rep.get('kind') or ''),
                                    'choice': str(rep.get('choice') or ch),
                                    'effects': rep.get('effects') if isinstance(rep.get('effects'), list) else [],
                                    'minted': rep.get('minted') if isinstance(rep.get('minted'), list) else [],
                                    'burned': rep.get('burned') if isinstance(rep.get('burned'), list) else [],
                                    'human_hint': str(rep.get('human_hint') or ''),
                                    'tick': int(rep.get('tick') or 0),
                                }
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                    expedition_result = None

                expedition_has_choice = (isinstance(expedition_state.get('session_id'), str) and isinstance(expedition_state.get('choice_taken'), str))

# Determine actions (suggestions only, no writes)
                actions = []
                notes = []

                dungeon = None
                dungeon_result = None

                if expedition_has_choice and expedition_result is None:
                    notes.append("expedition_result_unavailable")

                at_tile = (int(player_xy.get("x") or 0) == int(x) and int(player_xy.get("y") or 0) == int(y))
                travel_active = bool(travel_state.get("active"))

                # Travel suggestion: if player is not at tile, offer travel (unless travel already active).
                if not at_tile:
                    if travel_active:
                        notes.append("travel_in_progress")
                    else:
                        actions.append("travel_here")

                    # Remote info: don't offer local actions when not physically on tile.
                    notes.append("requires_location")
                    if not scanned:
                        notes.append("scan_requires_location")

                    if poi_data and poi_data.get("type") == "dungeon":
                        notes.append("dungeon_requires_location")

                    if village and isinstance(village, dict):
                        npc = village.get("npc")
                        if npc and isinstance(npc, dict):
                            notes.append("attack_npc_requires_location")
                        else:
                            owner_id = str(village.get("owner_id") or "")
                            if owner_id and owner_id != str(player_id):
                                notes.append("raid_requires_location")

                    if bool(expedition_state.get("active")):
                        notes.append("expedition_requires_location")
                else:
                    # Local actions: only when standing on the tile.
                    if not scanned:
                        actions.append("scan")
                        notes.append("tile_not_scanned")

                    if poi_data and poi_data.get("type") == "dungeon":
                        tier = int(poi_data.get("tier") or 1)
                        # SSOT inventory lives in items.json (keys are item ids).
                        has_key_t3 = False
                        key_item_id = "key/dungeon_t3"
                        try:
                            items_p = wd / "items.json"
                            if items_p.exists():
                                idoc = json.loads(items_p.read_text(encoding="utf-8"))
                                players = idoc.get("players") if isinstance(idoc, dict) else None
                                prec = players.get(str(player_id)) if isinstance(players, dict) else None
                                inv = prec.get("items") if isinstance(prec, dict) else None
                                slot = inv.get(key_item_id) if isinstance(inv, dict) else None
                                if isinstance(slot, dict) and int(slot.get("qty") or 0) > 0:
                                    has_key_t3 = True
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                            has_key_t3 = False

                        # Player-facing loop: travel first, then action becomes available at the tile.
                        requires_key = bool(int(tier) >= 3)
                        if requires_key and not has_key_t3:
                            # Fail-closed UI gating: do not advertise an action that will be rejected.
                            notes.append("dungeon_requires_key_t3")
                            notes.append("blocked:dungeon_enter:requires_key_tier_3")
                        else:
                            actions.append("dungeon_enter")
                        # Provide structured dungeon info for UI (contracted object).
                        dungeon = {
                            "tier": int(tier),
                            "requires_key": bool(requires_key),
                            "required_key_item_id": key_item_id if requires_key else None,
                            "has_key": bool(has_key_t3) if requires_key else True,
                            "at_tile": True,
                            # Player-facing hint: make the key source explicit so UI doesn't hardcode game design.
                            "human_hint": "Key is obtained from expeditions." if (requires_key and not has_key_t3) else "",
                        }

                    # Village actions (NPC camps + PvP raid)
                    # Use SSOT village resolved from villages.json (do not rely on map tile payload).
                    if village and isinstance(village, dict) and bool(village_id):
                        npc = village.get("npc")
                        if npc and isinstance(npc, dict):
                            actions.append("attack_npc")
                        else:
                            owner_id = str(village.get("owner_id") or "")
                            if owner_id and owner_id != str(player_id):
                                actions.append("raid")

                    # Expeditions: start or choose (DnD-style)
                    if travel_active:
                        notes.append("travel_in_progress")
                    else:
                        if bool(expedition_state.get("active")):
                            actions.append("expedition_choose")
                        else:
                            actions.append("expedition_start")

                # Dungeon result feedback: if the player entered/resolved a dungeon on this tile,
                # show a short stable summary derived from reports (no log parsing in UI).
                try:
                    reports_dir = wd / "reports"
                    if reports_dir.exists():
                        # 1) Prefer latest dungeon_enter_<tx>.json for this tile/player.
                        best_enter = None
                        best_enter_tick = -1
                        for rp in sorted([p for p in reports_dir.iterdir() if p.is_file()], key=lambda p: p.name):
                            n = rp.name
                            if not n.startswith("dungeon_enter_") or not n.endswith(".json"):
                                continue
                            try:
                                rdoc = json.loads(rp.read_text(encoding="utf-8"))
                            except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                                continue
                            if not isinstance(rdoc, dict):
                                continue
                            if str(rdoc.get("schema") or "") != "dungeon_enter_report_v1":
                                continue
                            if str(rdoc.get("player_id") or "") != str(player_id):
                                continue
                            if int(rdoc.get("x") or 0) != int(x) or int(rdoc.get("y") or 0) != int(y):
                                continue
                            try:
                                rt = int(rdoc.get("tick") or 0)
                            except (OSError, ValueError, TypeError):
                                rt = 0
                            if rt >= best_enter_tick:
                                best_enter_tick = rt
                                best_enter = rdoc
                        if isinstance(best_enter, dict):
                            dungeon_result = {
                                "schema": "dungeon_result_summary_v1",
                                "kind": "enter",
                                "tick": int(best_enter.get("tick") or 0),
                                "dungeon_id": str(best_enter.get("dungeon_id") or ""),
                                "ok": bool(best_enter.get("ok")),
                                "requires_key": bool(best_enter.get("requires_key")),
                                "human_hint": "Dungeon entered. Open the Dungeon tab to continue." if bool(best_enter.get("ok")) else "",
                            }

                        # 2) If a resolved dungeon report exists for this tile/player, show it too (overrides enter).
                        best_res = None
                        best_res_tick = -1
                        for rp in sorted([p for p in reports_dir.iterdir() if p.is_file()], key=lambda p: p.name):
                            n = rp.name
                            if not n.startswith("dungeon_") or not n.endswith(".json"):
                                continue
                            if n.startswith("dungeon_enter_"):
                                continue
                            try:
                                rdoc = json.loads(rp.read_text(encoding="utf-8"))
                            except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                                continue
                            if not isinstance(rdoc, dict):
                                continue
                            if str(rdoc.get("schema") or "") != "dungeon_report_v0":
                                continue
                            if str(rdoc.get("player_id") or "") != str(player_id):
                                continue
                            if int(rdoc.get("x") or 0) != int(x) or int(rdoc.get("y") or 0) != int(y):
                                continue
                            try:
                                rt = int(rdoc.get("tick") or 0)
                            except (OSError, ValueError, TypeError):
                                rt = 0
                            if rt >= best_res_tick:
                                best_res_tick = rt
                                best_res = rdoc
                        if isinstance(best_res, dict):
                            loot = best_res.get("loot") if isinstance(best_res.get("loot"), dict) else {}
                            dungeon_result = {
                                "schema": "dungeon_result_summary_v1",
                                "kind": "resolved",
                                "tick": int(best_res.get("tick") or 0),
                                "dungeon_id": str(best_res.get("dungeon_id") or ""),
                                "ok": True,
                                "human_hint": str(best_res.get("note") or "Dungeon resolved."),
                                "loot": loot,
                                "items": best_res.get("items") if isinstance(best_res.get("items"), list) else [],
                            }
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                    dungeon_result = dungeon_result

                # Sort deterministically
                actions.sort()
                notes.sort()

                # Map Guidance SSOT (v1): deterministic recommendation without POI leaks.
                # NO-LEAK: dungeon/poi recommendations only derive from scanned/seen state.
                map_guidance = None
                try:
                    if isinstance(player_doc, dict):
                        mg = compute_map_guidance_v1(
                            workdir=str(wd),
                            player_id=str(player_id),
                            player_doc=player_doc,
                            world_seed=str(seed),
                            get_tile=lambda xx, yy: self._get_tile_world_aware(xx, yy, seed, workdir=wd),
                            bounds=50,
                        )
                        if isinstance(mg, dict) and mg.get("schema") == "map_guidance_v1":
                            rt = mg.get("recommended_target")
                            # Validate reason codes exist in catalog (fail-closed to null guidance).
                            if isinstance(rt, dict):
                                rcs = rt.get("reason_codes")
                                if isinstance(rcs, list):
                                    repo_root = Path(__file__).resolve().parents[2]
                                    reasons_path = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
                                    reasons_doc = json.loads(reasons_path.read_text(encoding="utf-8")) if reasons_path.exists() else {}
                                    rc_map = reasons_doc.get("reasons") if isinstance(reasons_doc, dict) else None
                                    if not isinstance(rc_map, dict):
                                        raise MapGuidanceContractError("reasons_catalog_invalid")
                                    for rc in sorted([str(x) for x in rcs], key=lambda s: str(s)):
                                        if rc not in rc_map:
                                            raise MapGuidanceContractError("unknown_reason_code")
                            map_guidance = mg
                except (MapGuidanceContractError, OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                    map_guidance = None

                # Progress Pressure SSOT (v1): stagnation / storage full / unused key / research available.
                # NO-LEAK: pressure uses only player_doc, village_panel, and map_guidance (which already obeys scans).
                progress_pressure = None
                try:
                    panel = None
                    if isinstance(village_state_hint, dict):
                        vp = village_state_hint.get("village_panel")
                        if isinstance(vp, dict) and str(vp.get("schema") or "") in {"village_panel_v1", "village_panel_v2"}:
                            panel = vp
                    if isinstance(player_doc, dict):
                        pp = compute_progress_pressure_v1(
                            workdir=str(wd),
                            tick=int(tick),
                            player_id=str(player_id),
                            player_doc=player_doc,
                            village_panel=panel,
                            map_guidance=map_guidance,
                            stagnation_ticks=20,
                        )
                        if isinstance(pp, dict) and pp.get("schema") == "progress_pressure_v1":
                            # Validate reason codes exist in catalog (fail-closed to null pressure).
                            rcs = pp.get("reasons")
                            if isinstance(rcs, list):
                                repo_root = Path(__file__).resolve().parents[2]
                                reasons_path = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
                                reasons_doc = json.loads(reasons_path.read_text(encoding="utf-8")) if reasons_path.exists() else {}
                                rc_map = reasons_doc.get("reasons") if isinstance(reasons_doc, dict) else None
                                if not isinstance(rc_map, dict):
                                    raise ProgressPressureContractError("reasons_catalog_invalid")
                                for rc in sorted([str(x) for x in rcs], key=lambda s: str(s)):
                                    if rc not in rc_map:
                                        raise ProgressPressureContractError("unknown_reason_code")
                            progress_pressure = pp
                except (ProgressPressureContractError, OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
                    progress_pressure = None
                
                resp = {
                    "ok": True,
                    "schema": "tile_explain_v1",
                    "tick": tick,
                    "x": x,
                    "y": y,
                    "player_xy": player_xy,
                    "travel": travel_state,
                    "research": research_state,
                    "village_id": village_id,
                    "village_state_hint": village_state_hint,
                    "village_upgrade_options": village_upgrade_options,
                    "expedition": expedition_state,
                    "expedition_node": expedition_node,
                    "expedition_result": expedition_result,
                    "seen": seen,
                    "scanned": scanned,
                    "poi": poi_data,
                    "notes": notes,
                    "actions": actions,
                    "dungeon": dungeon,
                    "dungeon_result": dungeon_result,
                    "map_guidance": map_guidance,
                    "progress_pressure": progress_pressure,
                }

                # Questline (retention): computed from logs, read-only.
                try:
                    from game.mvp.questline_v1 import compute_quest_progress
                    qp = compute_quest_progress(str(wd), str(player_id))
                    if isinstance(qp, dict) and str(qp.get("schema") or "") == "questline_progress_v1":
                        resp["questline"] = qp
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                    # Fail-closed: omit questline.
                    pass

                # Optional: Surface deterministic region identity (map-first dominance scaffolding).
                # Gate: AURION_UI_TILE_REGION=1
                if str(os.environ.get("AURION_UI_TILE_REGION") or "").strip() == "1":
                    try:
                        from game.mvp.region_control import region_id_for
                        rid = region_id_for(int(x), int(y), size=10)
                        resp["region"] = {"schema": "tile_region_v1", "region_id": str(rid)}
                    except (ImportError, ValueError, TypeError):
                        # Fail-closed: omit region field.
                        pass

                # Optional: Surface deterministic region OWNER (politics scaffolding).
                # Gate: AURION_UI_TILE_REGION_OWNER=1
                if str(os.environ.get("AURION_UI_TILE_REGION_OWNER") or "").strip() == "1":
                    try:
                        rs = 10
                        rx = int(x) // int(rs)
                        ry = int(y) // int(rs)
                        region_key = f"{rx}:{ry}"
                        # Use ops/world computation (no side-effects).
                        from game.mvp.region_control_v1 import compute_region_control
                        rep = compute_region_control(str(wd), region_size=int(rs))
                        regions = rep.get("regions") if isinstance(rep, dict) else None
                        row = regions.get(region_key) if isinstance(regions, dict) else None
                        if isinstance(row, dict):
                            tag = str(row.get("tag") or "")
                            villages_n = int(row.get("villages") or 0)
                            breakdown = row.get("breakdown") if isinstance(row.get("breakdown"), dict) else {}

                            # Optional: player alliance relation hint (pure projection).
                            # This is UI-only metadata; engine ignores it.
                            your_tag = ""
                            your_villages = 0
                            relation = "foreign"
                            try:
                                alliances_p = Path(wd) / "alliances.json"
                                if alliances_p.exists():
                                    alliances_txt = alliances_p.read_text(encoding="utf-8")
                                    alliances_obj = json.loads(alliances_txt)
                                    member_of = alliances_obj.get("member_of") if isinstance(alliances_obj, dict) else None
                                    if isinstance(member_of, dict):
                                        t = member_of.get(str(player_id))
                                        if isinstance(t, str) and t.strip():
                                            your_tag = str(t).strip()
                            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                your_tag = ""

                            if your_tag:
                                try:
                                    your_villages = int(breakdown.get(your_tag) or 0)
                                except (ValueError, TypeError):
                                    your_villages = 0
                                if your_tag == tag:
                                    relation = "controller"
                                elif your_villages > 0:
                                    relation = "contested"
                                else:
                                    relation = "foreign"
                            # Deterministic breakdown list.
                            items = [{"tag": str(t), "villages": int(n)} for t, n in sorted(breakdown.items(), key=lambda kv: str(kv[0]))]
                            resp["region_owner"] = {
                                "schema": "tile_region_owner_v1",
                                "region_key": str(region_key),
                                "tag": tag,
                                "villages": int(villages_n),
                                "breakdown": items,
                                "your_tag": str(your_tag),
                                "your_villages": int(your_villages),
                                "relation": str(relation),
                            }
                    except (ImportError, OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        # Fail-closed: omit field.
                        pass









                # Optional: Surface combat tactics context (MAX BATTLE v1) for map UX.
                # Gate: AURION_UI_COMBAT_TACTICS=1
                if str(os.environ.get("AURION_UI_COMBAT_TACTICS") or "").strip() == "1":
                    try:
                        repo_root = Path(__file__).resolve().parents[2]
                        cat = _load_battle_tactics_catalog_v1(repo_root=repo_root)
                        allowed_atk = _allowed_tactics_by_tag_v1(tactics_catalog=cat, tag="attack")
                        allowed_def = _allowed_tactics_by_tag_v1(tactics_catalog=cat, tag="defense")
                        # UI should not spam buttons; cap attacker suggestions deterministically.
                        allowed_atk_ui = _baseline_attacker_tactics_ui_v1(allowed_attack=allowed_atk)
                        # Baseline defender tactics are restricted for MVP stability.
                        allowed_def_ui = _baseline_defender_tactics_ui_v1(allowed_defense=[str(x) for x in allowed_def])
                        players_doc = self._load_json("players.json", {"schema": "players_v0", "players": {}})
                        your_def = _default_defense_tactic_for_player_v1(players_doc=players_doc if isinstance(players_doc, dict) else {}, player_id=str(player_id), allowed_defense=allowed_def_ui)

                        defender_def = "FORTIFY_DELAY"
                        defender_id = ""
                        try:
                            if isinstance(resp.get("village_id"), str) and resp.get("village_id"):
                                villages_doc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                                vmap = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
                                vrec = vmap.get(str(resp.get("village_id"))) if isinstance(vmap, dict) else None
                                defender_id = str((vrec or {}).get("owner_id") or "")
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            defender_id = ""

                        if defender_id:
                            defender_def = _default_defense_tactic_for_player_v1(players_doc=players_doc if isinstance(players_doc, dict) else {}, player_id=str(defender_id), allowed_defense=allowed_def_ui)

                        # Optional: Provide deterministic CTAs to set your default defense tactic.
                        # UI should treat this as a convenience surface; truth is still changed only by tick.
                        # Cap variants to keep UI compact.
                        def_variants: List[Dict[str, Any]] = []
                        # Clear option first.
                        def_variants.append(
                            {
                                "title": "Clear",
                                "command_type": "SET_DEFAULT_DEFENSE_TACTIC",
                                "payload_b64": _b64_json_canonical(payload={"tactic": ""}),
                            }
                        )
                        for tac in allowed_def_ui[:4]:
                            def_variants.append(
                                {
                                    "title": str(tac),
                                    "command_type": "SET_DEFAULT_DEFENSE_TACTIC",
                                    "payload_b64": _b64_json_canonical(payload={"tactic": str(tac)}),
                                }
                            )

                        resp["combat_tactics"] = {
                            "schema": "tile_combat_tactics_v1",
                            "allowed": allowed_atk_ui,
                            "allowed_defender": allowed_def_ui,
                            "your_default_defense_tactic": str(your_def),
                            "defender_default_defense_tactic": str(defender_def),
                            "set_default_defense_variants": def_variants,
                        }
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        # Fail-closed: omit field.
                        pass


                # Optional: Surface region STATUS (relationship to controller) for map UX.
                # Gate: AURION_UI_TILE_REGION_STATUS=1
                if str(os.environ.get("AURION_UI_TILE_REGION_STATUS") or "").strip() == "1":
                    try:
                        ro = resp.get("region_owner") if isinstance(resp, dict) else None
                        status = "foreign"
                        controller_tag = ""
                        your_tag2 = ""
                        if isinstance(ro, dict) and str(ro.get("schema") or "") == "tile_region_owner_v1":
                            status = str(ro.get("relation") or "foreign")
                            controller_tag = str(ro.get("tag") or "")
                            your_tag2 = str(ro.get("your_tag") or "")
                        badge = "Foreign"
                        hint = "Region is controlled by another alliance."
                        if status == "controller":
                            badge = "You control"
                            hint = "Your alliance controls this region."
                        elif status == "contested":
                            badge = "Contested"
                            hint = "Your alliance has presence here. Increase presence to flip control."
                        elif status == "foreign" and your_tag2 == "":
                            badge = "No alliance"
                            hint = "Join an alliance to contest region control."
                        resp["region_status"] = {
                            "schema": "tile_region_status_v1",
                            "status": str(status),
                            "controller_tag": str(controller_tag),
                            "your_tag": str(your_tag2),
                            "badge": str(badge),
                            "human_hint": str(hint),
                        }
                    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                        pass

                # Optional: Surface ACTION CARDS (deterministic CTA scaffolding) for map UX.
                # Gate: AURION_UI_ACTION_CARDS=1
                # NOTE: This does not change the legacy `actions: [str]` list.
                if str(os.environ.get("AURION_UI_ACTION_CARDS") or "").strip() == "1":
                    try:
                        ro = resp.get("region_owner") if isinstance(resp, dict) else None
                        rs = resp.get("region_status") if isinstance(resp, dict) else None

                        # Base cards list is deterministic in ordering.
                        cards = []

                        # 1) Alliance onboarding cue (no deterministic tag choice → no command CTA).
                        your_tag0 = ""
                        if isinstance(ro, dict) and str(ro.get("schema") or "") == "tile_region_owner_v1":
                            your_tag0 = str(ro.get("your_tag") or "")
                        if not your_tag0:
                            cards.append({
                                "schema": "tile_action_card_v1",
                                "id": "join_alliance",
                                "title": "Join an alliance",
                                "human_hint": "Join or create an alliance to participate in region control.",
                                "can_start": False,
                                "cta": None,
                            })

                        # 2) Direct Raid card on enemy village tiles.
                        # This mirrors the deterministic Raid CTA rule used by next_action.
                        acts0 = actions if isinstance(actions, list) else []
                        if "raid" in acts0:
                            raid_cta0 = None
                            raid_hint0 = "Raid is unavailable."
                            can0 = False
                            try:
                                villages_doc0 = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                                vmap0 = villages_doc0.get("villages") if isinstance(villages_doc0.get("villages"), dict) else {}
                                from_vid0 = _deterministic_first_owned_village_id(villages_doc=villages_doc0, player_id=str(player_id))
                                to_vid0 = str(village_id or "").strip()
                                if not from_vid0:
                                    raid_hint0 = "Raid is unavailable: missing player village."
                                elif not to_vid0:
                                    raid_hint0 = "Raid is unavailable: missing target village."
                                elif str(from_vid0) == str(to_vid0):
                                    raid_hint0 = "Raid is unavailable: cannot raid own village."
                                else:
                                    fv0 = vmap0.get(str(from_vid0)) if isinstance(vmap0, dict) else None
                                    troops0 = _deterministic_min_troops_payload(v=fv0 if isinstance(fv0, dict) else {}, cap=5)
                                    if not troops0:
                                        raid_hint0 = "Raid is unavailable: no troops in your village."
                                    else:
                                        payload0 = {
                                            "from_village_id": str(from_vid0),
                                            "to_village_id": str(to_vid0),
                                            "troops": dict(troops0),
                                            "mode": "RAID",
                                            "intent": "raid",
                                        }
                                        raid_cta0 = {"command_type": "ATTACK", "payload_b64": _b64_json_canonical(payload=payload0)}
                                        raid_hint0 = "Raid the village on this tile."
                                        can0 = True
                            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                raid_cta0 = None
                                raid_hint0 = "Raid is unavailable: data is unavailable."
                                can0 = False

                            cards.append({
                                "schema": "tile_action_card_v1",
                                "id": "raid",
                                "title": "Raid",
                                "human_hint": str(raid_hint0),
                                "can_start": bool(can0),
                                "cta": raid_cta0 if bool(can0) else None,
                            })

                        # 3) Region contest/defend CTA: pick a deterministic enemy village in the same region.
                        # This reuses the existing deterministic troop payload rule used by Raid.
                        def _pick_enemy_village_in_region_v1(villages_doc, alliances_doc, region_key, controller_tag, player_id_str):
                            vmap2 = (villages_doc.get("villages") or {}) if isinstance(villages_doc, dict) else {}
                            member_of = alliances_doc.get("member_of") if isinstance(alliances_doc, dict) else None
                            if not isinstance(vmap2, dict):
                                return ""
                            # Compute region grid from region_key.
                            try:
                                parts = str(region_key).split(":")
                                rx_i = int(parts[0])
                                ry_i = int(parts[1])
                            except (ValueError, TypeError, IndexError):
                                return ""
                            # Candidate: enemy villages in same region, preferably controller's villages.
                            cand = []
                            for vid in sorted([k for k in vmap2.keys() if isinstance(k, str)]):
                                vv = vmap2.get(vid)
                                if not isinstance(vv, dict):
                                    continue
                                # Skip NPC villages for region PvP cards (they use a different loop/command).
                                npc3 = vv.get("npc")
                                if isinstance(npc3, dict):
                                    continue
                                try:
                                    vx, vy = int(vv.get("x") or 0), int(vv.get("y") or 0)
                                except (ValueError, TypeError):
                                    continue
                                if (vx // 10) != rx_i or (vy // 10) != ry_i:
                                    continue
                                owner_id2 = str(vv.get("owner_id") or "")
                                if not owner_id2:
                                    continue
                                # Skip own villages.
                                if owner_id2 == str(player_id_str):
                                    continue
                                tag2 = ""
                                if isinstance(member_of, dict):
                                    t = member_of.get(owner_id2)
                                    if isinstance(t, str) and t.strip():
                                        tag2 = str(t).strip()
                                # Prefer controller-tag villages if provided.
                                pref = 0
                                if controller_tag and tag2 == controller_tag:
                                    pref = 1
                                cand.append((pref, str(vid)))
                            if not cand:
                                return ""
                            cand.sort(key=lambda t: (-int(t[0]), str(t[1])))
                            return str(cand[0][1])

                        # Build CTA only if we can deterministically pick a target AND deterministically form troops.
                        region_key2 = ""
                        controller_tag2 = ""
                        status2 = ""
                        if isinstance(ro, dict) and str(ro.get("schema") or "") == "tile_region_owner_v1":
                            region_key2 = str(ro.get("region_key") or "")
                            controller_tag2 = str(ro.get("tag") or "")
                        if isinstance(rs, dict) and str(rs.get("schema") or "") == "tile_region_status_v1":
                            status2 = str(rs.get("status") or "")

                        if region_key2 and status2 in {"controller", "contested", "foreign"}:
                            # Load docs needed for deterministic selection.
                            villages_doc2 = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                            alliances_doc2 = self._load_json("alliances.json", {"schema": "alliances_v0", "alliances": {}, "member_of": {}})
                            players_doc2 = self._load_json("players.json", {"schema": "players_v0", "players": {}})
                            repo_root = Path(__file__).resolve().parents[2]
                            cat2 = _load_battle_tactics_catalog_v1(repo_root=repo_root)
                            allowed_atk2 = _allowed_tactics_by_tag_v1(tactics_catalog=cat2, tag="attack")
                            allowed_def2 = _allowed_tactics_by_tag_v1(tactics_catalog=cat2, tag="defense")
                            allowed_atk2_ui = _baseline_attacker_tactics_ui_v1(allowed_attack=allowed_atk2) if allowed_atk2 else ["AGGRESSIVE_PUSH", "FORTIFY_DELAY"]
                            target_vid = _pick_enemy_village_in_region_v1(
                                villages_doc=villages_doc2 if isinstance(villages_doc2, dict) else {},
                                alliances_doc=alliances_doc2 if isinstance(alliances_doc2, dict) else {},
                                region_key=region_key2,
                                controller_tag=controller_tag2,
                                player_id_str=str(player_id),
                            )
                            if target_vid:
                                # Deterministic Raid CTA (same rule as tile_explain.next_action Raid).
                                raid_cta = None
                                variants2 = []
                                try:
                                    vmap2 = villages_doc2.get("villages") if isinstance(villages_doc2.get("villages"), dict) else {}
                                    from_vid2 = _deterministic_first_owned_village_id(villages_doc=villages_doc2, player_id=str(player_id))
                                    fv2 = vmap2.get(str(from_vid2)) if isinstance(vmap2, dict) else None
                                    troops2 = _deterministic_min_troops_payload(v=fv2 if isinstance(fv2, dict) else {}, cap=5)
                                    if from_vid2 and troops2:
                                        # Defender tactic (player-configured) if available, otherwise deterministic fallback.
                                        def_owner2 = ""
                                        try:
                                            tv2 = vmap2.get(str(target_vid)) if isinstance(vmap2, dict) else None
                                            def_owner2 = str((tv2 or {}).get("owner_id") or "")
                                        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError):
                                            def_owner2 = ""
                                        def_tac2 = _default_defense_tactic_for_player_v1(
                                            players_doc=players_doc2 if isinstance(players_doc2, dict) else {},
                                            player_id=def_owner2,
                                            allowed_defense=allowed_def2,
                                        )

                                        # Provide deterministic tactic variants (attacker chooses).
                                        variants2 = []
                                        for atk_tac2 in allowed_atk2_ui:
                                            payload2 = {
                                                "from_village_id": str(from_vid2),
                                                "to_village_id": str(target_vid),
                                                "troops": dict(troops2),
                                                "mode": "RAID",
                                                "intent": "raid",
                                                "attacker_tactic": str(atk_tac2),
                                                "defender_tactic": str(def_tac2),
                                            }
                                            variants2.append({"title": str(atk_tac2), "command_type": "ATTACK", "payload_b64": _b64_json_canonical(payload=payload2)})
                                        raid_cta = variants2[0] if variants2 else None
                                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                    raid_cta = None

                                # Always surface the card; fail-closed when CTA cannot be formed.
                                if status2 == "controller":
                                    cards.append({
                                        "schema": "tile_action_card_v1",
                                        "id": "defend_region",
                                        "title": "Defend region",
                                        "human_hint": "Your alliance controls this region. Raid rival presence to defend control." if raid_cta is not None else "Defend region is unavailable: no troops in your village.",
                                        "can_start": bool(raid_cta is not None),
                                        "cta": raid_cta,
                                        "cta_variants": variants2 if raid_cta is not None else [],
                                    })
                                elif status2 == "contested":
                                    cards.append({
                                        "schema": "tile_action_card_v1",
                                        "id": "contest_region",
                                        "title": "Contest region",
                                        "human_hint": "Your alliance has presence here. Raid the controller to flip control." if raid_cta is not None else "Contest region is unavailable: no troops in your village.",
                                        "can_start": bool(raid_cta is not None),
                                        "cta": raid_cta,
                                        "cta_variants": variants2 if raid_cta is not None else [],
                                    })
                                else:
                                    cards.append({
                                        "schema": "tile_action_card_v1",
                                        "id": "harass_region",
                                        "title": "Harass controller",
                                        "human_hint": "Raid the controlling alliance to start applying pressure in this region." if raid_cta is not None else "Harass is unavailable: no troops in your village.",
                                        "can_start": bool(raid_cta is not None),
                                        "cta": raid_cta,
                                        "cta_variants": variants2 if raid_cta is not None else [],
                                    })
                            else:
                                # No deterministic enemy target in region.
                                cards.append({
                                    "schema": "tile_action_card_v1",
                                    "id": "no_region_target",
                                    "title": "No regional target",
                                    "human_hint": "No enemy villages were found in this region.",
                                    "can_start": False,
                                    "cta": None,
                                })

                        resp["action_cards"] = {
                            "schema": "tile_action_cards_v1",
                            "items": cards,
                        }
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                        # Fail-closed: omit action_cards.
                        pass
                # v420+: Next Action fallback for map panel (canonical-only).
                # Projection only (no side-effects) and safe even when village_panel is omitted.
                na_title = ""
                na_hint = ""
                na_can = False
                na_cta = None
                na_kind = "none"
                na_disabled_reason = ""
                na_suggested_payload = None
                try:
                    # Determine player status (for fail-closed CTAs).
                    try:
                        pstatus = str((player_doc or {}).get("status") or "").strip().upper()
                    except (OSError, ValueError, TypeError, UnicodeDecodeError):
                        pstatus = ""

                    # Highest priority: if travel is already active, show Wait (fail-closed), even if player is dormant.
                    ts = travel_state if isinstance(travel_state, dict) else {}
                    if bool(ts.get("active")) or str(ts.get("status") or "").upper() in {"TRAVELING", "IN_PROGRESS", "ACTIVE"}:
                        ft = (ts.get("finish_tick") if isinstance(ts, dict) else None)
                        if ft is None:
                            ft = ts.get("arrive_tick")
                        ft_i = int(ft) if isinstance(ft, int) else None
                        na_title = "Wait"
                        na_kind = "wait"
                        na_disabled_reason = "travel_active"
                        if ft_i is not None:
                            na_hint = f"Travel in progress (finishes at tick {ft_i})."
                        else:
                            na_hint = "Travel in progress."
                        na_can = False
                        na_cta = None

                    # Dormant players have no actionable CTAs (fail-closed).
                    elif pstatus == "DORMANT":
                        na_title = "No action"
                        na_kind = "none"
                        na_disabled_reason = "player_dormant"
                        na_hint = "Player is dormant. Register / activate the player before starting actions."
                        na_can = False
                        na_cta = None

                    else:
                        acts = actions if isinstance(actions, list) else []
                        # Priority order is explicit and deterministic (no dict-order heuristics).
                        if "dungeon_enter" in acts:
                            na_title = "Dungeon"
                            na_kind = "dungeon"
                            na_hint = "Enter the dungeon on this tile."
                            na_can = True
                            na_suggested_payload = {"x": int(x), "y": int(y)}
                            na_cta = {
                                "command_type": "DUNGEON_ENTER",
                                "payload_b64": _b64_json_canonical(payload=na_suggested_payload),
                            }
                        else:
                            # Market: evaluate before expedition when standing at own village.
                            try:
                                at_tile = (int(player_xy.get("x") or 0) == int(x)) and (int(player_xy.get("y") or 0) == int(y))
                            except (OSError, ValueError, TypeError):
                                at_tile = False

                            market_cta = None
                            market_hint = ""
                            if bool(at_tile) and isinstance(village_id, str) and village_id and (str(village_owner_id or "") == str(player_id)):
                                try:
                                    from game.mvp.wallet import compute_wallet_balances
                                    wd = str(self._get_workdir())
                                    balances = compute_wallet_balances(wd)
                                    have_gold = int((balances.get(str(player_id)) or {}).get("GOLD") or 0)
                                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                                    have_gold = 0

                                try:
                                    mdoc = self._load_json("hero_market.json", {"schema": "hero_market_v1", "schema_version": 1, "seq": 0, "offers": []})
                                    offers = mdoc.get("offers") if isinstance(mdoc, dict) else None
                                    offers = offers if isinstance(offers, list) else []
                                    parsed = []
                                    for off in offers:
                                        if not isinstance(off, dict):
                                            continue
                                        oid = str(off.get("offer_id") or "").strip()
                                        price = off.get("price") if isinstance(off.get("price"), dict) else {}
                                        if not oid or str(price.get("currency") or "") != "GOLD":
                                            continue
                                        try:
                                            amt = int(price.get("amount") or 0)
                                        except (OSError, ValueError, TypeError):
                                            amt = 0
                                        if amt <= 0:
                                            continue
                                        parsed.append({"offer_id": oid, "amount": int(amt)})
                                    parsed.sort(key=lambda r: (int(r.get("amount") or 0), str(r.get("offer_id") or "")))
                                    if parsed:
                                        cheapest = parsed[0]
                                        need = int(cheapest.get("amount") or 0)
                                        if have_gold >= need:
                                            market_cta = {
                                                "command_type": "HERO_MARKET_BUY",
                                                "payload_b64": _b64_json_canonical(payload={"offer_id": str(cheapest.get("offer_id") or "")}),
                                            }
                                            market_hint = "Buy the cheapest hero market offer."
                                        else:
                                            market_hint = f"Hero market: need {need} GOLD (have {have_gold})."
                                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                    market_cta = None
                                    market_hint = ""

                            if isinstance(market_cta, dict) and str(market_cta.get("payload_b64") or ""):
                                na_title = "Market"
                                na_kind = "market"
                                na_hint = market_hint or "Hero market action is available."
                                na_can = True
                                na_cta = market_cta

                            # Expedition choice is higher priority than PvP (it blocks progress).
                            elif "expedition_choose" in acts:
                                na_title = "Expedition"
                                na_kind = "expedition"
                                na_hint = "Choose an expedition option."
                                ss = expedition_state if isinstance(expedition_state, dict) else {}
                                session_id = str(ss.get("session_id") or "").strip()
                                ch = ss.get("choices") if isinstance(ss.get("choices"), list) else []
                                ch2 = sorted([str(c) for c in ch if isinstance(c, str) and str(c).strip()])
                                if session_id and ch2:
                                    na_can = True
                                    na_suggested_payload = {"session_id": session_id, "choice": ch2[0]}
                                    na_cta = {
                                        "command_type": "EXPEDITION_CHOOSE",
                                        "payload_b64": _b64_json_canonical(payload=na_suggested_payload),
                                    }
                                else:
                                    na_disabled_reason = "missing_expedition_choice"
                                    na_can = False
                                    na_cta = None

                            elif "attack_npc" in acts:
                                # NPC camp attack: deterministic minimal troop package.
                                try:
                                    villages_doc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                                    vmap = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
                                    from_vid = _deterministic_first_owned_village_id(villages_doc=villages_doc, player_id=str(player_id))
                                    to_vid = str(village_id or "").strip()

                                    can = False
                                    hint = "Attack is unavailable."
                                    cta = None
                                    if not from_vid:
                                        hint = "Attack is unavailable: missing player village."
                                        na_disabled_reason = "missing_player_village"
                                    elif not to_vid:
                                        hint = "Attack is unavailable: missing target village."
                                        na_disabled_reason = "missing_target_village"
                                    elif str(from_vid) == str(to_vid):
                                        hint = "Attack is unavailable: cannot attack own village."
                                        na_disabled_reason = "cannot_attack_own_village"
                                    else:
                                        fv = vmap.get(str(from_vid))
                                        troops = _deterministic_min_troops_payload(v=fv if isinstance(fv, dict) else {}, cap=5)
                                        if not troops:
                                            hint = "Attack is unavailable: no troops in your village."
                                            na_disabled_reason = "no_troops"
                                        else:
                                            payload = {
                                                "from_village_id": str(from_vid),
                                                "to_village_id": str(to_vid),
                                                "troops": dict(troops),
                                                "mode": "NPC",
                                            }
                                            na_suggested_payload = dict(payload)
                                            cta = {"command_type": "ATTACK", "payload_b64": _b64_json_canonical(payload=payload)}
                                            hint = "Attack the NPC camp on this tile."
                                            can = True
                                    na_kind = "attack"
                                    na_title = "Attack"
                                    na_hint = hint
                                    na_can = bool(can)
                                    na_cta = cta if bool(can) else None
                                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                    na_title = "Attack"
                                    na_kind = "attack"
                                    na_disabled_reason = "data_unavailable"
                                    na_hint = "Attack is unavailable: data is unavailable."
                                    na_can = False
                                    na_cta = None

                            elif "raid" in acts:
                                # PvP raid: deterministic minimal troop package, fail-closed if not startable.
                                try:
                                    villages_doc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                                    vmap = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
                                    from_vid = _deterministic_first_owned_village_id(villages_doc=villages_doc, player_id=str(player_id))

                                    to_vid = str(village_id or "").strip()
                                    can = False
                                    hint = "Raid is unavailable."
                                    cta = None

                                    if not from_vid:
                                        hint = "Raid is unavailable: missing player village."
                                        na_disabled_reason = "missing_player_village"
                                    elif not to_vid:
                                        hint = "Raid is unavailable: missing target village."
                                        na_disabled_reason = "missing_target_village"
                                    elif str(from_vid) == str(to_vid):
                                        hint = "Raid is unavailable: cannot raid own village."
                                        na_disabled_reason = "cannot_raid_own_village"
                                    else:
                                        fv = vmap.get(str(from_vid))
                                        troops = _deterministic_min_troops_payload(v=fv if isinstance(fv, dict) else {}, cap=5)
                                        if not troops:
                                            hint = "Raid is unavailable: no troops in your village."
                                            na_disabled_reason = "no_troops"
                                        else:
                                            payload = {
                                                "from_village_id": str(from_vid),
                                                "to_village_id": str(to_vid),
                                                "troops": dict(troops),
                                                "mode": "RAID",
                                                "intent": "raid",
                                            }
                                            na_suggested_payload = dict(payload)
                                            cta = {"command_type": "ATTACK", "payload_b64": _b64_json_canonical(payload=payload)}
                                            hint = "Raid the village on this tile."
                                            can = True

                                    na_title = "Raid"
                                    na_kind = "raid"
                                    na_hint = hint
                                    na_can = bool(can)
                                    na_cta = cta if bool(can) else None
                                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                    na_title = "Raid"
                                    na_kind = "raid"
                                    na_disabled_reason = "data_unavailable"
                                    na_hint = "Raid is unavailable: data is unavailable."
                                    na_can = False
                                    na_cta = None
                            elif "expedition_start" in acts:
                                na_title = "Expedition"
                                na_kind = "expedition"
                                na_hint = "Start an expedition at this tile."
                                na_can = True
                                na_suggested_payload = {"x": int(x), "y": int(y)}
                                na_cta = {
                                    "command_type": "EXPEDITION_START",
                                    "payload_b64": _b64_json_canonical(payload=na_suggested_payload),
                                }
                            elif "travel_here" in acts:
                                na_title = "Travel"
                                na_kind = "travel"
                                na_hint = f"Travel to ({int(x)}, {int(y)})."
                                na_can = True
                                na_suggested_payload = {"to_x": int(x), "to_y": int(y)}
                                na_cta = {
                                    "command_type": "TRAVEL_START",
                                    "payload_b64": _b64_json_canonical(payload=na_suggested_payload),
                                }
                            elif "scan" in acts:
                                na_title = "Scan"
                                na_kind = "scan"
                                na_hint = "Scan the area to reveal tiles (fog-of-war)."
                                na_can = True
                                na_suggested_payload = {"x": int(x), "y": int(y), "radius": 2}
                                na_cta = {
                                    "command_type": "SCAN_AREA",
                                    "payload_b64": _b64_json_canonical(payload=na_suggested_payload),
                                }
                            else:
                                na_title = "No action"
                                na_kind = "none"
                                # Prefer deterministic hint derived from notes (when present).
                                na_hint = "No canonical next action is available on this tile."
                                if isinstance(notes, list) and notes:
                                    pref = [
                                        "travel_requires_location",
                                        "scan_requires_location",
                                        "expedition_requires_location",
                                        "dungeon_requires_location",
                                        "raid_requires_location",
                                    ]
                                    for code in pref:
                                        if code in notes:
                                            if code == "travel_requires_location":
                                                na_hint = "Travel is unavailable: player location is unknown."
                                                na_disabled_reason = "missing_location"
                                            elif code == "scan_requires_location":
                                                na_hint = "Scan is unavailable: player location is unknown."
                                                na_disabled_reason = "missing_location"
                                            elif code == "expedition_requires_location":
                                                na_hint = "Expedition is unavailable: player location is unknown."
                                                na_disabled_reason = "missing_location"
                                            elif code == "dungeon_requires_location":
                                                na_hint = "Dungeon is unavailable: player location is unknown."
                                                na_disabled_reason = "missing_location"
                                            elif code == "raid_requires_location":
                                                na_hint = "Raid is unavailable: player location is unknown."
                                                na_disabled_reason = "missing_location"
                                            break
                                na_can = False
                                na_cta = None
                except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                    na_title = "No action"
                    na_kind = "none"
                    na_disabled_reason = "data_unavailable"
                    na_hint = "No canonical next action is available on this tile."
                    na_can = False
                    na_cta = None

                resp["next_action"] = {
                    "schema": "tile_next_action_v1",
                    "kind": str(na_kind),
                    "title": str(na_title),
                    "human_hint": str(na_hint),
                    "can_start": bool(na_can),
                    "disabled_reason": str(na_disabled_reason) if (not bool(na_can) and str(na_disabled_reason)) else "",
                    "suggested_payload": na_suggested_payload if isinstance(na_suggested_payload, dict) else None,
                    "cta": na_cta if bool(na_can) else None,
                    "default_tactic": "",
                    "tactic_preview_effects": [],
                }

                # Combat tactics presets for UI (SSOT).
                try:
                    tactics_catalog = _load_battle_tactics_catalog_v1(repo_root=_repo_root())
                    tactics_map = tactics_catalog.get('tactics') if isinstance(tactics_catalog.get('tactics'), dict) else {}
                    presets = []
                    if isinstance(tactics_map, dict):
                        for tid in sorted([k for k in tactics_map.keys() if isinstance(k, str)]):
                            cfg = tactics_map.get(tid)
                            if not isinstance(cfg, dict):
                                continue
                            tags = cfg.get('tags')
                            tag_list = [str(x) for x in tags] if isinstance(tags, list) else []
                            presets.append({
                                'tactic_id': str(tid),
                                'tags': tag_list,
                                'tactic_effect_summary': _tactic_effect_summary_v1(tactics_catalog=tactics_catalog, tactic_id=str(tid)),
                            })
                    defaults = tactics_catalog.get('defaults') if isinstance(tactics_catalog.get('defaults'), dict) else {}
                    default_att = str(defaults.get('attacker') or 'AGGRESSIVE_PUSH')
                    default_def = str(defaults.get('defender') or 'FORTIFY_DELAY')
                    # Player-level override for defender baseline (if present).
                    try:
                        players_doc = self._load_json('players.json', {'schema': 'players_v0', 'players': {}})
                        pmap = players_doc.get('players') if isinstance(players_doc.get('players'), dict) else {}
                        pdef = pmap.get(str(player_id)) if isinstance(pmap, dict) else None
                        if isinstance(pdef, dict):
                            tdef = str(pdef.get('default_defense_tactic') or '').strip()
                            if tdef:
                                default_def = tdef
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        _ = 0
                    resp['next_action']['tactics_presets'] = presets
                    resp['next_action']['default_tactics'] = {'attacker': default_att, 'defender': default_def}
                    resp['next_action']['default_tactic'] = str(default_att)
                    # Preview effects for UI: deterministic list in the same order as presets.
                    preview: list[dict] = []
                    for it in presets:
                        tid = str(it.get('tactic_id') or '').strip()
                        if not tid:
                            continue
                        preview.append({
                            'tactic_id': tid,
                            'effect_breakdown': _tactic_effect_breakdown_ui_v1(tactics_catalog=tactics_catalog, tactic_id=tid),
                        })
                    resp['next_action']['tactic_preview_effects'] = preview
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    resp['next_action']['tactics_presets'] = []
                    resp['next_action']['default_tactics'] = {'attacker': 'AGGRESSIVE_PUSH', 'defender': 'FORTIFY_DELAY'}
                    resp['next_action']['default_tactic'] = 'AGGRESSIVE_PUSH'
                    resp['next_action']['tactic_preview_effects'] = []

                # Optional: top PvP targets (map-first baseline). Gate: AURION_UI_PVP_TARGETS=1.
                if str(os.environ.get("AURION_UI_PVP_TARGETS") or "").strip() == "1":
                    try:
                        # Defaults (contract): fields exist when feature gate is enabled.
                        resp["pvp_can_attack"] = False
                        resp["pvp_can_raid"] = False
                        resp["disabled_reason_code"] = "pvp_unavailable"
                        resp["suggested_payload"] = None
                        resp["pvp_targets_top3"] = []

                        # Only surface on owned village tile.
                        at_tile2 = False
                        try:
                            at_tile2 = (int(player_xy.get("x") or 0) == int(x)) and (int(player_xy.get("y") or 0) == int(y))
                        except (OSError, ValueError, TypeError):
                            at_tile2 = False
                        if bool(at_tile2) and isinstance(village_id, str) and village_id and (str(village_owner_id or "") == str(player_id)):
                            villages_doc = self._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
                            vmap2 = villages_doc.get("villages") if isinstance(villages_doc.get("villages"), dict) else {}
                            from_vid2 = _deterministic_first_owned_village_id(villages_doc=villages_doc, player_id=str(player_id))
                            fv2 = vmap2.get(str(from_vid2)) if isinstance(vmap2, dict) else None
                            troops2 = _deterministic_min_troops_payload(v=fv2 if isinstance(fv2, dict) else {}, cap=5)
                            have_troops = bool(troops2)

                            # Root-level gates for UI (SSOT for CTA eligibility).
                            # These are projections only; they must never cause side-effects.
                            resp["pvp_can_attack"] = bool(from_vid2 and have_troops)
                            resp["pvp_can_raid"] = bool(from_vid2 and have_troops)
                            if not from_vid2:
                                resp["disabled_reason_code"] = "missing_player_village"
                            elif not have_troops:
                                resp["disabled_reason_code"] = "no_troops"
                            else:
                                resp["disabled_reason_code"] = "ok"

                            candidates: List[Dict[str, Any]] = []
                            for vid, vrec in (vmap2.items() if isinstance(vmap2, dict) else []):
                                if not isinstance(vid, str):
                                    continue
                                if str(vid) == str(from_vid2):
                                    continue
                                if not isinstance(vrec, dict):
                                    continue
                                oid = str(vrec.get("owner_id") or "")
                                if not oid or oid == str(player_id):
                                    continue
                                try:
                                    vx = int(vrec.get("x") or 0)
                                    vy = int(vrec.get("y") or 0)
                                except (OSError, ValueError, TypeError):
                                    continue
                                dist = abs(int(vx) - int(x)) + abs(int(vy) - int(y))
                                tile_id = f"{int(vx)}:{int(vy)}"
                                candidates.append({"village_id": str(vid), "tile_id": tile_id, "x": int(vx), "y": int(vy), "distance": int(dist)})
                            # Deterministic ordering (SSOT):
                            # - For legacy pvp_targets.items: distance asc, village_id asc (back-compat tests/UI).
                            # - For new pvp_targets_top3: distance asc, then stable hash(tile_id), then tile_id.
                            candidates_items = sorted(
                                candidates,
                                key=lambda r: (int(r.get("distance") or 0), str(r.get("village_id") or "")),
                            )
                            candidates_top3 = sorted(
                                candidates,
                                key=lambda r: (
                                    int(r.get("distance") or 0),
                                    _stable_hash_tile_id_int(tile_id=str(r.get("tile_id") or "")),
                                    str(r.get("tile_id") or ""),
                                ),
                            )

                            if not candidates and str(resp.get("disabled_reason_code") or "") == "ok":
                                resp["disabled_reason_code"] = "no_targets"

                            out_items: List[Dict[str, Any]] = []
                            out_top3: List[Dict[str, Any]] = []
                            for rec in candidates_items[:3]:
                                to_vid2 = str(rec.get("village_id") or "")
                                can2 = bool(have_troops) and bool(from_vid2) and bool(to_vid2)
                                reason2 = ""
                                cta2 = None
                                suggested_payload2 = None
                                disabled_reason_code2 = "ok"
                                if not from_vid2:
                                    can2 = False
                                    reason2 = "missing_player_village"
                                    disabled_reason_code2 = "missing_player_village"
                                elif not to_vid2:
                                    can2 = False
                                    reason2 = "missing_target_village"
                                    disabled_reason_code2 = "missing_target_village"
                                elif not have_troops:
                                    can2 = False
                                    reason2 = "no_troops"
                                    disabled_reason_code2 = "no_troops"
                                else:
                                    payload2 = {
                                        "from_village_id": str(from_vid2),
                                        "to_village_id": str(to_vid2),
                                        "troops": dict(troops2),
                                        "mode": "ATTACK",
                                        "intent": "battle",
                                    }
                                    suggested_payload2 = dict(payload2)
                                    cta2 = {"command_type": "ATTACK", "payload_b64": _b64_json_canonical(payload=payload2)}
                                    # Root-level suggested payload: first startable target.
                                    if resp.get("suggested_payload") is None:
                                        resp["suggested_payload"] = dict(payload2)
                                out_items.append(
                                    {
                                        "village_id": str(to_vid2),
                                        "x": int(rec.get("x") or 0),
                                        "y": int(rec.get("y") or 0),
                                        "tile_id": str(rec.get("tile_id") or ""),
                                        "distance": int(rec.get("distance") or 0),
                                        "can_start": bool(can2),
                                        "disabled_reason": str(reason2) if (not bool(can2) and str(reason2)) else "",
                                        "disabled_reason_code": str(disabled_reason_code2),
                                        "suggested_payload": suggested_payload2,
                                        "cta": cta2 if bool(can2) else None,
                                    }
                                )

                            # New SSOT for UI: top-3 targets (distance, then stable tile hash).
                            for rec in candidates_top3[:3]:
                                to_vid2 = str(rec.get("village_id") or "")
                                can2 = bool(have_troops) and bool(from_vid2) and bool(to_vid2)
                                reason2 = ""
                                suggested_payload2 = None
                                disabled_reason_code2 = "ok"
                                if not from_vid2:
                                    can2 = False
                                    reason2 = "missing_player_village"
                                    disabled_reason_code2 = "missing_player_village"
                                elif not to_vid2:
                                    can2 = False
                                    reason2 = "missing_target_village"
                                    disabled_reason_code2 = "missing_target_village"
                                elif not have_troops:
                                    can2 = False
                                    reason2 = "no_troops"
                                    disabled_reason_code2 = "no_troops"
                                else:
                                    payload2 = {
                                        "from_village_id": str(from_vid2),
                                        "to_village_id": str(to_vid2),
                                        "troops": dict(troops2),
                                        "mode": "ATTACK",
                                        "intent": "battle",
                                    }
                                    suggested_payload2 = dict(payload2)
                                out_top3.append(
                                    {
                                        "tile_id": str(rec.get("tile_id") or ""),
                                        "distance": int(rec.get("distance") or 0),
                                        "action_kind": "attack",
                                        "reason_disabled": str(reason2) if (not bool(can2) and str(reason2)) else "",
                                        "disabled_reason_code": str(disabled_reason_code2),
                                        "suggested_payload": suggested_payload2,
                                    }
                                )

                            resp["pvp_targets"] = {"schema": "tile_pvp_targets_v1", "items": out_items}
                            resp["pvp_targets_top3"] = out_top3
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                        # Fail-closed: omit pvp_targets.
                        pass

                # Optional world-goal hint for map UI. Default OFF to keep tile_explain_v1 stable.
                # Enable with AURION_UI_WORLD_GOAL_TILE=1.
                if os.getenv("AURION_UI_WORLD_GOAL_TILE", "0") == "1":
                    try:
                        resp["world_goal_hint"] = build_tile_world_goal_hint_v1(work_root=Path(self._get_workdir()), player_id=str(player_id))
                    except VillagePanelWorldGoalError:
                        resp["world_goal_hint"] = {
                            "schema": "tile_world_goal_hint_v1",
                            "goal": "Control regions",
                            "overall_winner": "",
                            "top_dominance": [],
                            "human_hint": "World goal: control regions. Evidence report is unavailable.",
                        }
                if resp.get("village_upgrade_options") is None:
                    resp.pop("village_upgrade_options", None)

                self._send_json(200, resp)
                return
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "tile_explain_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service tile_explain exception", str(e))
            return

        if path == "/api/game/regions":
            q = parse_qs(u.query or "")
            try:
                size = int((q.get("size") or ["10"])[0] or 10)
            except (OSError, UnicodeDecodeError, ValueError):
                size = 10
            size = max(1, min(50, int(size)))

            try:
                limit = int((q.get("limit") or ["30"])[0] or 30)
            except (OSError, UnicodeDecodeError, ValueError):
                limit = 30
            limit = max(1, min(200, int(limit)))

            villages = self._load_json("villages.json", {"schema":"villages_v0","villages":{}})
            from game.mvp.region_control import compute_region_scores
            scores = compute_region_scores(villages, size=size)
            items = [{"region_id": rid, "score": int(sc)} for rid, sc in scores.items()]
            items.sort(key=lambda r: (-int(r.get("score") or 0), str(r.get("region_id") or "")))
            self._send_json(200, {"schema":"regions_v1","size": int(size), "items": items[:limit]})
            return

        if path == "/api/game/regions/player":
            q = parse_qs(u.query or "")
            player_id = str((q.get("player_id") or [""])[0] or "").strip()
            if not player_id:
                self._send_json(400, {"error":"missing_player_id"})
                return
            try:
                size = int((q.get("size") or ["10"])[0] or 10)
            except (OSError, UnicodeDecodeError, ValueError):
                size = 10
            size = max(1, min(50, int(size)))

            villages = self._load_json("villages.json", {"schema":"villages_v0","villages":{}})
            from game.mvp.region_control import player_regions, overextension_penalty
            preg = player_regions(villages, size=size)
            regs = sorted(list(preg.get(player_id, set())))
            pen = float(overextension_penalty(set(regs), max_regions=3))
            self._send_json(200, {"schema":"player_regions_v1","player_id": player_id, "size": int(size), "regions": regs, "prod_penalty_mult": pen})
            return

        if path == "/api/game/doctor":
            q = parse_qs(u.query or "")
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            # Legacy alias for Web UI bootstrap.
            # Keep it for backwards compatibility but mark as deprecated so new clients
            # use the canonical endpoint.
            payload = self._game_me_like_payload(u, str(player_id))
            if isinstance(payload, dict):
                payload = {**payload, "deprecated": True, "use": "/api/game/me"}
            self._send_json(200, payload)
            return

        
        # Root: if API is accessed directly (port 8098), return a helpful JSON instead of 404 noise.
        # (When web_root is configured, _serve_static_if_configured() will already have served index.html.)
        if path == "/":
            self._send_json(200, {
                "schema": "api_root_v1",
                "service": "aurion_game_api",
                "health": "/api/health",
                "game_health": "/api/game/health",
                "hint": "Open the Web UI (Mini App) on port 8088 (RUN_MINI_APP.cmd / RUN_BETA_STACK.cmd).",
            })
            return

        self._send_json(404, {"error": "not_found", "path": path})

    def do_POST(self) -> None:
        u = urlparse(self.path)
        # P51: session-aware dev API (POST can also carry session_id in body).
        q_all = parse_qs(u.query)
        self._request_session_id = (q_all.get("session_id") or [None])[0]
        path = u.path
        # Tick-based rate-limit context (no wall-clock).
        _set_rate_limit_context(
            self._current_tick(),
            self._tick_interval_seconds(),
            self._session_token_header(),
            self._get_workdir(),
        )


        # Open Beta one-click entrypoint (no thinking required).
        # This is intentionally handled before token enforcement so public beta can work
        # even when a token gate is configured for other endpoints.
        if path in ("/api/game/beta/start", "/api/game/session/start"):
            # Robustness: a malformed/empty JSON body MUST NOT crash the handler.
            # If it crashes, browsers show net::ERR_EMPTY_RESPONSE and the launcher looks "dead".
            try:
                body = self._read_json_body()
            except (ValueError,) as e:
                self._send_json(400, {"error": "bad_json", "detail": str(e)})
                return
            # Soft IP-based rate limit (anti-abuse; process-local).
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"

            # Local dev (loopback) can legitimately generate bursts:
            # - multiple tabs
            # - retries on slow cold-boot
            # - demo/onboarding flows
            # We keep the limiter for non-local deployments, but we either bypass
            # or loosen it for loopback to avoid "429 Too Many Requests" during
            # normal use.
            is_loopback = ip in ("127.0.0.1", "::1", "localhost") or ip.startswith("127.")

            # Idempotence window (ops-only): if beta/start is called repeatedly
            # within a short period, return the same payload instead of tripping
            # any limiter.
            workdir = self._get_workdir()

            # IMPORTANT: this cache must not leak across workdirs (tests + multi-session).
            cache_key = f"{ip}|{workdir}"

            now = time.monotonic()
            last = _BETA_START_LAST.get(cache_key)
            if last is not None:
                last_ts, last_payload = last
                if (now - last_ts) <= 2.0:
                    self._send_json(200, last_payload)
                    return

            # Only apply tight limits for non-loopback.
            if not is_loopback:
                rl = _rate_limit(f"ip:{ip}", limit_per_sec=5)
                if rl:
                    self._send_json(429, {"error": rl})
                    return
                rl_h = _rate_limit_window(f"beta_start_ip:{ip}", limit=200, window_seconds=3600)
                if rl_h:
                    self._send_json(429, {"error": rl_h})
                    return

            # If user runs from a clean work root, bootstrap minimal truth.
            # This keeps /api/game/beta/start usable without any pre-steps.
            # NOTE: init_workdir writes to wd/world.json (not wd/truth/world.json),
            # so we check wd/world.json to avoid re-initialising an existing workdir.
            wd = Path(workdir)
            world_p = wd / "world.json"
            need_init = False
            if not world_p.exists():
                need_init = True
            else:
                try:
                    _ = json.loads(world_p.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                    need_init = True

            if need_init:
                try:
                    from game.mvp.tick_runner import init_workdir as _init_workdir

                    _init_workdir(workdir=workdir, seed=1, season_length_ticks=1000)
                except (OSError, ValueError, RuntimeError, ImportError) as e:
                    # Fall back to explicit error (do not crash connection).
                    self._send_json(
                        500,
                        {
                            "error": "beta_start_bootstrap_failed",
                            "workdir": str(workdir),
                            "detail": str(e),
                        },
                    )
                    return

            try:
                from tools.enable_vertical_slice_v1 import enable_vs1

                enable_vs1(workdir)
            except (ImportError, OSError, ValueError, RuntimeError):
                pass

            guest_id = _beta_alloc_guest_id(workdir)
            desired = _normalize_name(body.get("desired_name") if isinstance(body, dict) else "")
            # Deterministic defaults
            nickname = desired or guest_id
            village_name = (desired + " Village").strip() if desired else f"{guest_id}_village"

            # Entry flow: honor a chosen faction when it is a real faction id.
            # Unknown/absent ids keep the REGISTER default (backward compatible).
            faction_id = ""
            raw_faction = str((body or {}).get("faction_id") or "").strip().lower()
            if raw_faction:
                try:
                    _fp = Path(_repo_root()) / "game" / "config" / "factions_v1.json"
                    _fdoc = json.loads(_fp.read_text(encoding="utf-8")) if _fp.exists() else {}
                    if raw_faction in ((_fdoc.get("factions") or {}) if isinstance(_fdoc, dict) else {}):
                        faction_id = raw_faction
                except (OSError, UnicodeDecodeError, ValueError):
                    faction_id = ""

            # Reserve next village sequence deterministically for nicer immediate UX.
            try:
                meta = self._load_json("world_meta.json", {"schema": "world_meta_v1", "world_seed": "1", "next_village_seq": 1, "map_radius": 10})
                seq = int((meta.get("next_village_seq", 1) or 1) if isinstance(meta, dict) else 1)
                reserved_vid = f"v_{seq:03d}"
            except (OSError, UnicodeDecodeError, ValueError):
                reserved_vid = ""

            # Deterministic spawn (seeded by world_meta cursor; no RNG/time)
            sx, sy = _beta_next_spawn(workdir, count=1)[0]
            scan_radius = 5
            try:
                scan_radius = int((body or {}).get("scan_radius") or 5)
            except (OSError, UnicodeDecodeError, ValueError):
                scan_radius = 5
            if scan_radius < 3:
                scan_radius = 3
            if scan_radius > 5:
                scan_radius = 5

            payload = {
                "nickname": nickname,
                "village_name": village_name,
                "x": int(sx) if sx is not None else 0,
                "y": int(sy) if sy is not None else 0,
                "reserved_village_id": reserved_vid,
                "starter_pack": {"wood": 150, "clay": 150, "iron": 120, "crop": 120},
                "starter_troops": {"militia": 2},
            }
            if faction_id:
                payload["faction_id"] = faction_id
            try:
                res = write_command(
                    workdir=self._get_workdir(),
                    player_id=guest_id,
                    command_type="REGISTER",
                    payload=payload,
                    client_request_id=f"beta_start_{guest_id}",
                )

                # For local demos and web launchers we want "one click -> ready now".
                # Apply at least one tick immediately unless explicitly disabled.
                if bool(payload.get("immediate_apply", True)):
                    from game.mvp import tick_runner as _tick_runner
                    from game.mvp.tick_runner import GameError
                    contract_path = Path(_repo_root()) / "game" / "contracts" / "game_contract_v0.json"
                    try:
                        _tick_runner.run_tick(
                            str(workdir),
                            contract_path=str(contract_path),
                        )
                    except (OSError, ValueError, RuntimeError, AssertionError, GameError) as e:
                        # Common dev failure mode: user keeps a persistent workdir across
                        # versions and the truth/commands folders no longer match schema.
                        # For the web UI, prefer a deterministic auto-recovery so the
                        # player can get back into a playable state without manual cleanup.
                        try:
                            import shutil
                            shutil.rmtree(wd / "truth", ignore_errors=True)
                            shutil.rmtree(wd / "commands", ignore_errors=True)
                            _tick_runner.init_workdir(str(workdir))
                            if not (wd / "world_meta.json").exists():
                                _write_truth_json_atomic(
                                    str(workdir),
                                    "world_meta.json",
                                    {
                                        "schema": "world_meta",
                                        "schema_version": 1,
                                        "world_seed": 1,
                                        "next_guest_seq": 1,
                                        "spawn_cursor": 0,
                                    },
                                )
                            # Re-issue the register command deterministically for this guest and re-run one tick.
                            sx, sy = _beta_next_spawn(str(workdir), count=1, commit=True)[0]
                            contract_p = Path(contract_path)
                            write_command(
                                workdir=str(workdir),
                                player_id=str(guest_id),
                                command_type="REGISTER",
                                payload={
                                    "nickname": str(guest_id),
                                    "village_name": f"{guest_id}_village",
                                    "faction_id": "ferrogoth",
                                    "x": int(sx),
                                    "y": int(sy),
                                },
                                client_request_id=f"session_start_recovery_{guest_id}",
                            )
                            _tick_runner.run_tick(str(workdir), contract_path=str(contract_p))
                        except (WriterError, OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e2:
                            self._send_json(
                                500,
                                {
                                    "error": "tick_failed",
                                    "detail": str(e),
                                    "recovery_failed": str(e2),
                                },
                            )
                            return

                # Reveal starting area (deterministic; uses tick time only)
                try:
                    write_command(
                        workdir=self._get_workdir(),
                        player_id=guest_id,
                        command_type="SCAN_AREA",
                        payload={"x": int(sx) if sx is not None else 0, "y": int(sy) if sy is not None else 0, "radius": int(scan_radius)},
                        client_request_id=f"beta_scan_{guest_id}",
                    )
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("beta_scan_write_failed", str(e))
                    pass
            except WriterError as e:
                # Player-facing rejected commands still need a Last Action Report.
                # This keeps 400 responses observable without mutating truth.
                try:
                    _lar_dir = Path(self._get_workdir()) / "reports"
                    _lar_dir.mkdir(parents=True, exist_ok=True)
                    _lar_name = _last_action_report_filename(str(guest_id))
                    _lar_doc = {
                        "schema": "last_action_report_v1",
                        "ok": False,
                        "status": "error",
                        "action_type": "REGISTER",
                        "player_id": str(guest_id),
                        "tick": int((self._load_world().get("tick") or 0) if isinstance(self._load_world(), dict) else 0),
                        "summary": f"REGISTER rejected: {e.code}",
                        "reason_code": str(e.code),
                        "reason_text": str(e),
                        "next_hint": "Check the reason code, adjust the command payload, then retry.",
                        "state_delta": {},
                    }
                    (_lar_dir / _lar_name).write_text(
                        json.dumps(_lar_doc, sort_keys=True, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                except (OSError, ValueError, TypeError) as lar_exc:
                    self._send_json(400, {"error": e.code, "detail": str(e), "last_action_report_written": False, "last_action_report_error": f"{type(lar_exc).__name__}: {lar_exc}"})
                    return
                self._send_json(400, {"error": e.code, "detail": str(e), "summary": f"REGISTER rejected: {e.code}", "reason_code": str(e.code), "next_hint": "Check the reason code, adjust the command payload, then retry.", "state_delta": {}, "last_action_report_written": True})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "beta_start_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            # observability: record player started (tick-based)
            try:
                from game.mvp.activity import append_event
                w = self._load_world()
                ct = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
                append_event(self._get_workdir(), event_type="player_started", tick=int(ct), player_id=str(guest_id), payload={"spawn": {"x": int(sx) if sx is not None else 0, "y": int(sy) if sy is not None else 0}})
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("player_started_event_failed", str(e))
                pass

            # v699 — seed NPC trader offer at world start (GET market routes stay read-only)
            try:
                from game.mvp.market_npc_offer_v1 import ensure_npc_trader_offer
                from game.mvp.market import MarketError

                w = self._load_world()
                seed = int((w.get("seed") or 1) if isinstance(w, dict) else 1)
                ensure_npc_trader_offer(self._get_workdir(), world_seed=seed)
            # This is NON-ESSENTIAL housekeeping — seeding a trader offer — and it must
            # never be able to kill the player's POST. MarketError (base Exception, e.g.
            # offer_cap_reached once the NPC trader has piled up its cap of open offers on
            # a long-running world) is not an OSError/ValueError, so it was escaping this
            # handler and taking beta/start down with it. Catch the market/runtime failures
            # the quick route already guards, log, and swallow.
            except (ImportError, OSError, ValueError, TypeError, KeyError,
                    RuntimeError, AssertionError, MarketError) as e:
                ops_warn("beta_start_npc_offer_failed", str(e))
                pass


            resp_obj = {
                "ok": True,
                "world_id": "S1",
                "player_id": guest_id,
                "session_token": make_session_token(
                    guest_id,
                    current_tick=self._current_tick(),
                    ttl_ticks=self._session_ttl_ticks(),
                ),
                "village_id": reserved_vid or None,
                # CONTRACT art.1 (audit 2026-07-16): the chosen commander name
                # was persisted (REGISTER nickname) but never returned, so the
                # client could not display the name it just sent and fell back
                # to the anonymous label. Echo the resolved display name.
                "display_name": nickname,
                "spawn": {"x": int(sx) if sx is not None else 0, "y": int(sy) if sy is not None else 0},
                "scan_radius": int(scan_radius),
                "starter_pack": payload["starter_pack"],
                "ui": {"next": "onboarding_step_1"},
                "writer": res,
            }
            _BETA_START_LAST[str(cache_key)] = (float(now), resp_obj)
            self._send_json(200, resp_obj)
            return

        # OPS: deterministic support bundle export (for user bug reports).
        # Protected by optional AURION_OPS_API_KEY to avoid public abuse.
        if path == "/api/ops/support_bundle/export":
            want_key = os.environ.get("AURION_OPS_API_KEY", "").strip()
            public_mode = (os.environ.get("AURION_PUBLIC_MODE", "").strip().lower() in ("1","true","yes","on"))
            if public_mode and not want_key:
                self._send_json(503, {"error": "ops_key_not_configured"})
                return
            if want_key:
                got_key = (self.headers.get("X-Aurion-API-Key") or "").strip()
                if got_key != want_key:
                    self._send_json(403, {"error": "ops_auth_required"})
                    return
            try:
                body = self._read_json_body()
            except (ValueError,) as e:
                self._send_json(400, {"error": "bad_json", "detail": str(e)})
                return
            tick = -1
            try:
                tick = int((body.get("tick") if isinstance(body, dict) else None) or (self._current_tick() or -1))
            except (OSError, UnicodeDecodeError, ValueError, TypeError):
                tick = -1
            try:
                from tools.support_bundle_export import export_support_bundle
                res = export_support_bundle(work_root=Path(self._get_workdir()), tick=int(tick))
            except (OSError, ValueError, TypeError, ImportError, RuntimeError) as e:
                self._send_json(500, {"ok": False, "error": "support_bundle_export_failed", "detail": str(e)})
                return
            if not res.ok or not res.bundle_path:
                self._send_json(500, {"ok": False, "error": res.error or "support_bundle_export_failed"})
                return
            # Return a relative name for download endpoint.
            try:
                workdir = Path(self._get_workdir()).resolve()
                bpath = Path(str(res.bundle_path)).resolve()
                rel = str(bpath.relative_to(workdir / "out")).replace("\\", "/")
            except (OSError, ValueError):
                rel = Path(str(res.bundle_path)).name
            self._send_json(
                200,
                {
                    "ok": True,
                    "schema": "ops_support_bundle_export_v1",
                    "bundle_name": rel,
                    "download_url": f"/api/ops/support_bundle/download?name={urllib.parse.quote(rel)}",
                },
            )
            return



        if path == "/api/game/ui/ping":
            # UI telemetry / activity ping. Keep it tolerant: never crash UI if malformed.
            try:
                body = self._read_json_body()
            except (OSError, UnicodeDecodeError, ValueError):
                body = {}
            if not isinstance(body, dict):
                body = {}
            player_id = str(body.get("player_id") or "").strip()
            kind = str(body.get("type") or body.get("kind") or "UI_PING").strip() or "UI_PING"
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            tick = 0
            try:
                tick = int(body.get("tick", 0))
            except (TypeError, ValueError):
                tick = 0
            append_activity_event(
                workdir=str(self._get_workdir()),
                event_type=kind,
                tick=tick,
                player_id=player_id,
            )
            self._send_json(200, {"ok": True})
            return



        # DAO v1 endpoints (belief tests + minimal governance apply)
        if path in ("/api/game/dao/propose", "/api/game/dao/vote", "/api/game/dao/apply", "/api/game/dao/apply_params_to_world"):
            try:
                body = self._read_json_body()
            except (OSError, UnicodeDecodeError, ValueError):
                self._send_json(400, {"error": "bad_json"})
                return
            if not isinstance(body, dict):
                self._send_json(400, {"error": "bad_json"})
                return
            try:
                from game.mvp import dao_engine_v1 as dao
                wd = Path(self._get_workdir())
                world = self._load_world()
                cur_tick = int((world.get("tick") or 0) if isinstance(world, dict) else 0)

                if path == "/api/game/dao/propose":
                    player_id = str(body.get("player_id") or "").strip()
                    title = str(body.get("title") or "").strip()
                    body_txt = str(body.get("body") or "")
                    kind = str(body.get("kind") or "generic")
                    payload = body.get("payload")
                    if not isinstance(payload, dict):
                        payload = {}
                    if not player_id or not title:
                        self._send_json(400, {"error": "missing_fields", "detail": "player_id and title required"})
                        return
                    pr = dao.propose(
                        workdir=wd,
                        player_id=player_id,
                        tick=int(cur_tick),
                        title=title,
                        body=body_txt,
                        kind=kind,
                        payload=payload,
                    )
                    pid = str((pr or {}).get("id") or "")
                    out = dict(pr) if isinstance(pr, dict) else {}
                    if "id" in out:
                        out.pop("id", None)
                    out["proposal_id"] = pid
                    self._send_json(200, {"ok": True, "proposal": out})
                    return

                if path == "/api/game/dao/apply":
                    # Apply passing 'params' proposals into ops/dao_effects_v1.json
                    # and expose them through dao_engine_v1.effective_params().
                    res = dao.apply_passed_param_proposals(workdir=wd, current_tick=int(cur_tick))
                    self._send_json(200, {"ok": True, **(res if isinstance(res, dict) else {})})
                    return
                if path == "/api/game/dao/apply_params_to_world":
                    # Explicitly persist the effective DAO params into world.json.
                    # This is gated by env to avoid accidental governance.
                    if str(os.getenv("AURION_DAO_APPLY_PARAMS_TO_WORLD", "0")).strip() != "1":
                        self._send_json(403, {"error": "dao_apply_disabled"})
                        return
                    res = dao.apply_effective_params_to_world(workdir=wd, current_tick=int(cur_tick))
                    self._send_json(200, {"ok": True, **(res if isinstance(res, dict) else {})})
                    return


                # /api/game/dao/vote
                player_id = str(body.get("player_id") or "").strip()
                proposal_id = str(body.get("proposal_id") or "").strip()
                choice = str(body.get("vote") or body.get("choice") or "").strip()
                if not player_id or not proposal_id or not choice:
                    self._send_json(400, {"error": "missing_fields", "detail": "player_id, proposal_id, vote required"})
                    return
                try:
                    dao.vote(workdir=wd, player_id=player_id, proposal_id=proposal_id, choice=choice)
                except ValueError as e:
                    self._send_json(400, {"error": "bad_vote", "detail": str(e)})
                    return
                self._send_json(200, {"ok": True})
                return
            except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, RuntimeError) as e:
                self._send_json(500, {"error": "dao_internal", "detail": str(e)})
                return
        if path == "/api/telegram/bootstrap":
            """Telegram Mini App one-click bootstrap.

            Goal: when the Mini App opens inside Telegram, the player must exist.
            - Derive player_id from verified initData (tg_<user_id>).
            - If player already has a village -> return session token + profile.
            - Else queue REGISTER (deterministic) and return queued status.

            This endpoint is intentionally narrow and deterministic. It never reads
            external network state and never uses randomness/time.
            """
            # Require real Telegram initData.
            try:
                init_data = str(self.headers.get("X-TG-InitData") or "").strip()
                if not init_data:
                    raise ValueError("missing_initData")
                bot_token = str(os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
                if not bot_token:
                    self._send_json(500, {"error": "missing_TELEGRAM_BOT_TOKEN"})
                    return
                fields = verify_init_data(init_data, bot_token=bot_token)
                user_raw = str(fields.get("user") or "").strip()
                if not user_raw:
                    raise ValueError("initData missing user")
                try:
                    user_obj = json.loads(user_raw)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    raise ValueError(f"initData user json invalid: {e}") from e
                uid = int(user_obj.get("id"))
            except ValueError as e:
                if str(e) == "missing_initData":
                    self._send_json(403, {"error": "missing initData"})
                else:
                    self._send_json(403, {"error": "unauthorized", "detail": str(e)})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(403, {"error": "unauthorized", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            player_id = player_id_from_telegram_user(uid)
            workdir = self._get_workdir()

            # Soft anti-abuse (process-local).
            rl = _rate_limit(f"tg_boot:{player_id}", limit_per_sec=2)
            if rl:
                self._send_json(429, {"error": rl})
                return

            try:
                status = read_status_summary(workdir, player_id=str(player_id))
            except (OSError, UnicodeDecodeError, ValueError):
                status = {}
            has_village = bool((status or {}).get("village_id"))

            if has_village:
                self._send_json(200, {
                    "ok": True,
                    "player_id": player_id,
                    "session_token": make_session_token(
                        player_id,
                        current_tick=self._current_tick(),
                        ttl_ticks=self._session_ttl_ticks(),
                    ),
                    "has_village": True,
                    "village_id": (status or {}).get("village_id"),
                    "tick": int((status or {}).get("tick") or 0),
                    "registered": True,
                })
                return

            # Queue a REGISTER command deterministically.
            username = str(user_obj.get("username") or "").strip()
            first = str(user_obj.get("first_name") or "").strip()
            nick = username or first or player_id
            # Deterministic spawn (uses world_meta cursor; no RNG/time)
            sx, sy = _beta_next_spawn(workdir, count=1)[0]
            village_name = (nick + " Village").strip() if nick else f"{player_id}_village"

            payload = {
                "nickname": nick,
                "village_name": village_name,
                "x": int(sx) if sx is not None else 0,
                "y": int(sy) if sy is not None else 0,
                "starter_pack": {"wood": 150, "clay": 150, "iron": 120, "crop": 120},
                "starter_troops": {"militia": 2},
                "telegram": {"user_id": int(uid), "username": username},
            }
            try:
                res = write_command(
                    workdir=workdir,
                    player_id=player_id,
                    command_type="REGISTER",
                    payload=payload,
                    client_request_id=f"tg_boot_{uid}",
                )
            except WriterError as e:
                # Player-facing rejected commands still need a Last Action Report.
                # This keeps 400 responses observable without mutating truth.
                try:
                    _lar_dir = Path(self._get_workdir()) / "reports"
                    _lar_dir.mkdir(parents=True, exist_ok=True)
                    _lar_name = _last_action_report_filename(str(player_id))
                    _lar_doc = {
                        "schema": "last_action_report_v1",
                        "ok": False,
                        "status": "error",
                        "action_type": "REGISTER",
                        "player_id": str(player_id),
                        "tick": int((self._load_world().get("tick") or 0) if isinstance(self._load_world(), dict) else 0),
                        "summary": f"REGISTER rejected: {e.code}",
                        "reason_code": str(e.code),
                        "reason_text": str(e),
                        "next_hint": "Check the reason code, adjust the command payload, then retry.",
                        "state_delta": {},
                    }
                    (_lar_dir / _lar_name).write_text(
                        json.dumps(_lar_doc, sort_keys=True, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                except (OSError, ValueError, TypeError) as lar_exc:
                    self._send_json(400, {"error": e.code, "detail": str(e), "last_action_report_written": False, "last_action_report_error": f"{type(lar_exc).__name__}: {lar_exc}"})
                    return
                self._send_json(400, {"error": e.code, "detail": str(e), "summary": f"REGISTER rejected: {e.code}", "reason_code": str(e.code), "next_hint": "Check the reason code, adjust the command payload, then retry.", "state_delta": {}, "last_action_report_written": True})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "telegram_bootstrap_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            # Observability
            try:
                from game.mvp.activity import append_event
                w = self._load_world()
                ct = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
                append_event(workdir, event_type="telegram_bootstrap", tick=int(ct), player_id=str(player_id), payload={"spawn": {"x": int(sx) if sx is not None else 0, "y": int(sy) if sy is not None else 0}})
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("telegram_bootstrap_event_failed", str(e))
                pass

            self._send_json(200, {
                "ok": True,
                "player_id": player_id,
                "session_token": make_session_token(
                    player_id,
                    current_tick=self._current_tick(),
                    ttl_ticks=self._session_ttl_ticks(),
                ),
                "has_village": False,
                "queued": True,
                "spawn": {"x": int(sx) if sx is not None else 0, "y": int(sy) if sy is not None else 0},
                "writer": res,
                "note": "Village will appear after the next tick (ticker runs every 2s in beta stack).",
            })
            return

        if path == "/api/game/onboarding/ack":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            key = str((body or {}).get("key") or "").strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"
            rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
            if rl_ip:
                # Soft-fail: avoid 429 retry storms in UI.
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "code": "ONB_RATE_LIMIT_IP",
                    "note": "Onboarding advance IP throttled; try again shortly.",
                    "applied": [],
                })
                return

            rl = _rate_limit(f"onb_ack:{player_id}", limit_per_sec=5)
            if rl:
                self._send_json(429, {"error": rl})
                return
            ok, res = _onboarding_ack(self._get_workdir(), player_id, key)
            if not ok:
                self._send_json(400, res)
                return
            self._send_json(200, res)
            return

        if path == "/api/game/onboarding/advance":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"
            rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
            if rl_ip:
                # Soft-fail: avoid 429 retry storms in UI.
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "code": "ONB_RATE_LIMIT_IP",
                    "note": "Onboarding advance IP throttled; try again shortly.",
                    "applied": [],
                })
                return
            rl = _rate_limit(f"onb_auto:{player_id}", limit_per_sec=20)
            if rl:
                # Soft-fail: keep write-gate deterministic but avoid 429 retry storms in UI.
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "code": "ONB_RATE_LIMIT",
                    "note": "Onboarding advance throttled; try again shortly.",
                    "applied": [],
                })
                return

            mode = str((body or {}).get("mode") or "AUTO").strip().upper()
            max_steps = int((body or {}).get("max_steps") or 6)
            workdir = self._get_workdir()

            # Determine player's village and spawn coords.
            st = read_status_summary(workdir, player_id=player_id)
            vid = st.get("village_id") or (st.get("village") or {}).get("id") if isinstance(st.get("village"), dict) else st.get("village_id")
            vx = None
            vy = None
            vrec = (st.get("village") if isinstance(st.get("village"), dict) else {})
            try:
                vx = int(vrec.get("x"))
                vy = int(vrec.get("y"))
            except (OSError, UnicodeDecodeError, ValueError, TypeError):
                vx = None
                vy = None

            if not vid:
                # Village may not exist yet (REGISTER queued, tick not processed).
                # Return OK (idempotent) to avoid UI retry storms and 429 spirals.
                self._send_json(200, {
                    "ok": True,
                    "queued": True,
                    "code": "ONB_WAIT_VILLAGE",
                    "note": "Village is not available yet; wait for the next tick.",
                    "applied": [],
                })
                return

            # Ensure a deterministic nearby NPC camp exists (always within range).
            opponent_id = "npc_001"
            if vx is not None and vy is not None:
                nx, ny = int(vx) + 2, int(vy) + 1
            else:
                # fallback: still deterministic
                nx, ny = 2, 1

            try:
                # create npc via REGISTER (idempotent via engine 'player_exists' reject)
                write_command(
                    workdir=workdir,
                    player_id=opponent_id,
                    command_type="REGISTER",
                    payload={
                        "nickname": "NPC",
                        "village_name": "NPC Camp",
                        "x": int(nx),
                        "y": int(ny),
                        "starter_pack": {"wood": 0, "clay": 0, "iron": 0, "crop": 0},
                        "starter_troops": {"militia": 2},
                    },
                    client_request_id="npc_register_v1",
                )
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("npc_register_write_failed", str(e))
                pass

            # Resolve NPC village_id (may appear after tick)
            st_npc = read_status_summary(workdir, player_id=opponent_id)
            to_vid = st_npc.get("village_id") or (st_npc.get("village") or {}).get("id") if isinstance(st_npc.get("village"), dict) else st_npc.get("village_id")

            applied = []
            if mode == "AUTO" and max_steps > 0:
                try:
                    write_command(workdir, player_id, "BUILD", {"village_id": str(vid), "building": "farm"}, client_request_id="onb_build_farm")
                    applied.append({"cmd": "BUILD", "building": "farm", "level": 1})
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("onboarding_build_farm_failed", str(e))
                    pass

            if mode == "AUTO" and max_steps > 1:
                try:
                    write_command(workdir, player_id, "TRAIN", {"village_id": str(vid), "unit": "militia", "count": 5}, client_request_id="onb_train_militia")
                    applied.append({"cmd": "TRAIN", "unit": "militia", "count": 5})
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("onboarding_train_militia_failed", str(e))
                    pass

            if mode == "AUTO" and max_steps > 2:
                # Do not enqueue ATTACK until troops are actually available (otherwise
                # the command is deterministically rejected and AUTO never completes).
                available_militia = 0
                try:
                    vdoc = json.loads((Path(workdir) / "villages.json").read_text(encoding="utf-8"))
                    vmap = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}
                    vrec = vmap.get(str(vid)) if isinstance(vmap, dict) else None
                    troops = (vrec.get("troops") or {}) if isinstance(vrec, dict) else {}
                    available_militia = int(troops.get("militia") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    available_militia = 0

                if to_vid and int(available_militia) >= 5:
                    try:
                        write_command(workdir, player_id, "ATTACK", {"from_village_id": str(vid), "to_village_id": str(to_vid), "troops": {"militia": 5}}, client_request_id="onb_attack_npc")
                        applied.append({"cmd": "ATTACK", "target": {"type": "NPC", "id": opponent_id}})
                    except (OSError, UnicodeDecodeError, ValueError) as e:
                        ops_warn("onboarding_attack_npc_failed", str(e))
                        pass

            # Deterministic, tick-based beta: do not wait on wall-clock.
            # AUTO advance is allowed to be called repeatedly (rate-limited above).
            # The ticker (or test harness) will advance ticks; once the battle report
            # exists, the next call returns DONE with report_id + replay_id.
            report_id = None
            replay_id = None
            try:
                rfiles = list_reports_for_player(workdir, player_id=player_id)
                if isinstance(rfiles, list):
                    for fn in rfiles:
                        if isinstance(fn, str) and fn.startswith("battle_") and fn.endswith(".json"):
                            report_id = fn
                            rj = read_report(workdir, fn)
                            rr = (rj.get("replay_ref") or {}) if isinstance(rj, dict) else {}
                            rpath = str(rr.get("path") or "").strip()
                            if rpath.startswith("replays/"):
                                replay_id = rpath.split("/", 1)[1]
                            break
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("onboarding_combat_report_scan_failed", str(e))
                pass

            status = "DONE" if report_id else "IN_PROGRESS"
            self._send_json(200, {
                "ok": True,
                "applied": applied,
                "result": {"report_id": report_id, "replay_id": replay_id},
                "status": status,
            })
            return

        if path == "/api/game/player/claim_name":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            name = str((body or {}).get("name") or "").strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"
            rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
            if rl_ip:
                # Soft-fail: avoid 429 retry storms in UI.
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "code": "ONB_RATE_LIMIT_IP",
                    "note": "Onboarding advance IP throttled; try again shortly.",
                    "applied": [],
                })
                return
            ok, res = _claim_player_name(self._get_workdir(), player_id, name)
            if not ok:
                self._send_json(400, res)
                return
            self._send_json(200, res)
            return

        if path == "/api/game/player/set_default_defense_tactic":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            tactic = str((body or {}).get("tactic") or "").strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            ok, res = _set_default_defense_tactic(self._get_workdir(), player_id, tactic)
            if not ok:
                self._send_json(400, res)
                return
            self._send_json(200, res)
            return

        if path == "/api/game/spawn/choose":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            option_id = str((body or {}).get("option_id") or "").strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not option_id:
                self._send_json(400, {"error": "missing_option_id"})
                return
            rl = _rate_limit(f"spawn_choose:{player_id}", limit_per_sec=3)
            if rl:
                self._send_json(429, {"error": rl})
                return
            rl_h = _rate_limit_window(f"spawn_choose_h:{player_id}", limit=30, window_seconds=3600)
            if rl_h:
                self._send_json(429, {"error": rl_h})
                return

            workdir = self._get_workdir()
            picks = _beta_peek_spawn(workdir, count=3)
            idx_map = {"opt_1": 0, "opt_2": 1, "opt_3": 2}
            if option_id not in idx_map:
                self._send_json(400, {"error": "bad_option_id"})
                return
            idx = idx_map[option_id]
            if idx >= len(picks):
                self._send_json(400, {"error": "option_not_available"})
                return
            sx, sy = picks[idx]

            desired = _normalize_name((body or {}).get("desired_name") or "")
            nickname = desired or player_id
            village_name = (desired + " Village").strip() if desired else f"{player_id}_village"

            reserved_vid = None
            try:
                meta = self._load_json("world_meta.json", {"schema": "world_meta_v1", "world_seed": "1", "next_village_seq": 1, "map_radius": 10})
                seq = int((meta.get("next_village_seq", 1) or 1) if isinstance(meta, dict) else 1)
                reserved_vid = f"v_{seq:03d}"
            except (OSError, UnicodeDecodeError, ValueError):
                reserved_vid = None

            scan_radius = 5
            try:
                scan_radius = int((body or {}).get("scan_radius") or 5)
            except (OSError, UnicodeDecodeError, ValueError):
                scan_radius = 5
            if scan_radius < 3:
                scan_radius = 3
            if scan_radius > 5:
                scan_radius = 5

            payload = {
                "nickname": nickname,
                "village_name": village_name,
                "x": int(sx) if sx is not None else 0,
                "y": int(sy) if sy is not None else 0,
                "reserved_village_id": reserved_vid or "",
                "starter_pack": {"wood": 150, "clay": 150, "iron": 120, "crop": 120},
                "starter_troops": {"militia": 2},
            }
            try:
                res = write_command(
                    workdir=workdir,
                    player_id=player_id,
                    command_type="REGISTER",
                    payload=payload,
                    client_request_id=f"spawn_choose_{player_id}",
                )
                try:
                    write_command(
                        workdir=workdir,
                        player_id=player_id,
                        command_type="SCAN_AREA",
                        payload={"x": int(sx) if sx is not None else 0, "y": int(sy) if sy is not None else 0, "radius": int(scan_radius)},
                        client_request_id=f"spawn_choose_scan_{player_id}",
                    )
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("spawn_choose_scan_write_failed", str(e))
                    pass
            except WriterError as e:
                # Player-facing rejected commands still need a Last Action Report.
                # This keeps 400 responses observable without mutating truth.
                try:
                    _lar_dir = Path(self._get_workdir()) / "reports"
                    _lar_dir.mkdir(parents=True, exist_ok=True)
                    _lar_name = _last_action_report_filename(str(player_id))
                    _lar_doc = {
                        "schema": "last_action_report_v1",
                        "ok": False,
                        "status": "error",
                        "action_type": "REGISTER",
                        "player_id": str(player_id),
                        "tick": int((self._load_world().get("tick") or 0) if isinstance(self._load_world(), dict) else 0),
                        "summary": f"REGISTER rejected: {e.code}",
                        "reason_code": str(e.code),
                        "reason_text": str(e),
                        "next_hint": "Check the reason code, adjust the command payload, then retry.",
                        "state_delta": {},
                    }
                    (_lar_dir / _lar_name).write_text(
                        json.dumps(_lar_doc, sort_keys=True, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                except (OSError, ValueError, TypeError) as lar_exc:
                    self._send_json(400, {"error": e.code, "detail": str(e), "last_action_report_written": False, "last_action_report_error": f"{type(lar_exc).__name__}: {lar_exc}"})
                    return
                self._send_json(400, {"error": e.code, "detail": str(e), "summary": f"REGISTER rejected: {e.code}", "reason_code": str(e.code), "next_hint": "Check the reason code, adjust the command payload, then retry.", "state_delta": {}, "last_action_report_written": True})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "spawn_choose_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            self._send_json(200, {
                "ok": True,
                "player_id": player_id,
                "village_id": reserved_vid,
                "spawn": {"x": int(sx) if sx is not None else 0, "y": int(sy) if sy is not None else 0},
                "scan_radius": int(scan_radius),
                "starter_pack": payload["starter_pack"],
                "ui": {"next": "onboarding_step_1"},
                "writer": res,
            })
            return



        # -------------------------
        # Alliances v0 (MVP)
        # -------------------------
        if path == "/api/game/alliances/create":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"
            rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
            if rl_ip:
                # Soft-fail: avoid 429 retry storms in UI.
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "code": "ONB_RATE_LIMIT_IP",
                    "note": "Onboarding advance IP throttled; try again shortly.",
                    "applied": [],
                })
                return

            rl_a = _rate_limit_window(f"alliance_create:{player_id}", limit=6, window_seconds=3600)
            if rl_a:
                self._send_json(429, {"error": rl_a})
                return
            tag = (body or {}).get("tag")
            name = (body or {}).get("name")
            from game.mvp.alliances import create_alliance, AllianceError
            try:
                res = create_alliance(self._get_workdir(), player_id=player_id, tag=tag, name=name)
            except AllianceError as e:
                self._send_json(400, {"error": e.code, "detail": str(e)})
                return
            self._send_json(200, res)


            return

        if path == "/api/game/alliances/join":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"
            rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
            if rl_ip:
                # Soft-fail: avoid 429 retry storms in UI.
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "code": "ONB_RATE_LIMIT_IP",
                    "note": "Onboarding advance IP throttled; try again shortly.",
                    "applied": [],
                })
                return

            rl_a = _rate_limit_window(f"alliance_join:{player_id}", limit=12, window_seconds=3600)
            if rl_a:
                self._send_json(429, {"error": rl_a})
                return
            tag = (body or {}).get("tag")
            from game.mvp.alliances import join_alliance, AllianceError
            try:
                res = join_alliance(self._get_workdir(), player_id=player_id, tag=tag)
            except AllianceError as e:
                self._send_json(400, {"error": e.code, "detail": str(e)})
                return
            self._send_json(200, res)


            return

        if path == "/api/game/alliances/leave":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"
            rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
            if rl_ip:
                # Soft-fail: avoid 429 retry storms in UI.
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "code": "ONB_RATE_LIMIT_IP",
                    "note": "Onboarding advance IP throttled; try again shortly.",
                    "applied": [],
                })
                return
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                self._send_json(400, {"error": "missing_client_request_id"})
                return

            from game.mvp.alliances import leave_alliance, AllianceError
            try:
                res = leave_alliance(self._get_workdir(), player_id=player_id, client_request_id=client_request_id)
            except AllianceError as e:
                self._send_json(400, {"error": e.code, "detail": e.detail})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "alliance_internal", "detail": str(e)})
                return
            self._send_json(200, res)

            return

        if path == "/api/game/alliance/kick":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            member_id = str((body or {}).get("member_id") or "").strip()
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            if not member_id:
                self._send_json(400, {"error": "missing_member_id"})
                return
            from game.mvp.alliances import kick_member, AllianceError
            try:
                res = kick_member(self._get_workdir(), actor_id=player_id, member_id=member_id)
            except AllianceError as e:
                self._send_json(400, {"error": e.code, "detail": e.detail})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "alliance_internal", "detail": str(e)})
                return
            self._send_json(200, res)
            return

        if path == "/api/game/alliance/rename":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            new_name = str((body or {}).get("name") or "").strip()
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            if not new_name:
                self._send_json(400, {"error": "missing_name"})
                return
            from game.mvp.alliances import rename_alliance, AllianceError
            try:
                res = rename_alliance(self._get_workdir(), actor_id=player_id, new_name=new_name)
            except AllianceError as e:
                self._send_json(400, {"error": e.code, "detail": e.detail})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "alliance_internal", "detail": str(e)})
                return
            self._send_json(200, res)
            return

        if path == "/api/game/alliance/transfer_leader":
            body = self._read_json_body()
            player_id = str((body or {}).get("player_id") or "").strip()
            new_leader_id = str((body or {}).get("new_leader_id") or "").strip()
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            if not new_leader_id:
                self._send_json(400, {"error": "missing_new_leader_id"})
                return
            from game.mvp.alliances import transfer_leadership, AllianceError
            try:
                res = transfer_leadership(self._get_workdir(), actor_id=player_id, new_leader_id=new_leader_id)
            except AllianceError as e:
                self._send_json(400, {"error": e.code, "detail": e.detail})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "alliance_internal", "detail": str(e)})
                return
            self._send_json(200, res)
            return



        # -------------------------
        # Market v0 (barter offers)
        # -------------------------
        from clients.game_api.market_session_route import handle_market_session_post as _hmsp
        if _hmsp(self, path):
            return

        if not self._require_token_if_configured():
            self._send_json(401, {"error": "unauthorized"})
            return

        # P51: dev sessions (create/delete)
        if path == "/api/game/session/create":
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev_mode_disabled"})
                return
            body = self._read_json_body()
            sid = str(body.get("session_id") or "").strip()
            if not sid:
                # Deterministic dev-only id: pick the lowest free integer S<N>
                # based on the current sessions registry, no time/random leaks.
                try:
                    reg0 = _load_sessions_registry()
                    used = set()
                    for it in (reg0.get("items") or []):
                        if isinstance(it, dict):
                            s = str(it.get("session_id") or "")
                            if s.startswith("S") and s[1:].isdigit():
                                used.add(int(s[1:]))
                    n = 1
                    while n in used:
                        n += 1
                    sid = f"S{n}"
                except (OSError, UnicodeDecodeError, ValueError):
                    sid = "S1"
            # session workdir lives under AURION_DATA_DIR/sessions/<sid>
            d = _data_dir()
            if d is None:
                self._send_json(400, {"error": "AURION_DATA_DIR_required"})
                return
            base = (d / "sessions" / sid).resolve()
            base.mkdir(parents=True, exist_ok=True)
            try:
                from aurion_core.repo_guard import assert_path_not_in_repo
                assert_path_not_in_repo(base)
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("repo_guard_base_check_failed", str(e))
                pass
            # init + demo seed for immediate play
            from game.mvp.tick_runner import init_workdir
            from game.mvp.demo_seed import seed_demo
            init_workdir(str(base), seed=1)
            seed_demo(str(base))

            reg = _load_sessions_registry()
            items = reg.get("items") if isinstance(reg, dict) else []
            if not isinstance(items, list):
                items = []
                reg["items"] = items
            # upsert
            items = [it for it in items if not (isinstance(it, dict) and str(it.get("session_id") or "") == sid)]
            items.append({"session_id": sid, "workdir": str(base)})
            reg["items"] = items
            _save_sessions_registry(reg)
            self._send_json(200, {"ok": True, "session_id": sid, "workdir": str(base)})
            return

        if path == "/api/game/session/delete":
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev_mode_disabled"})
                return
            body = self._read_json_body()
            sid = str(body.get("session_id") or "").strip()
            if not sid:
                self._send_json(400, {"error": "missing_session_id"})
                return
            reg = _load_sessions_registry()
            items = reg.get("items") if isinstance(reg, dict) else []
            wd = None
            keep = []
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict) and str(it.get("session_id") or "") == sid:
                        wd = str(it.get("workdir") or "").strip() or None
                        continue
                    keep.append(it)
            reg["items"] = keep
            _save_sessions_registry(reg)
            # dev-only delete files
            if wd:
                try:
                    import shutil
                    shutil.rmtree(wd, ignore_errors=True)
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("session_reset_rmtree_failed", str(e))
                    pass
            self._send_json(200, {"ok": True, "session_id": sid, "deleted_workdir": wd})
            return

        if path == "/api/game/dev_balance":
            # DEV-only: update balance config JSON.
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev mode disabled"})
                return
            try:
                ln = int(self.headers.get("Content-Length", "0") or "0")
            except (OSError, UnicodeDecodeError, ValueError):
                ln = 0
            raw = self.rfile.read(ln) if ln > 0 else b""
            try:
                payload = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(400, {"error": "invalid json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            data = payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
            if not isinstance(data, dict):
                self._send_json(400, {"error": "balance must be a JSON object"})
                return
            ok, msg = _validate_balance_payload(data)
            if not ok:
                self._send_json(400, {"error": "invalid balance", "detail": msg})
                return
            cfg_path = _balance_override_path(require_env=True)
            try:
                cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "write failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"ok": True, "path": str(cfg_path)})
            return
        if path == "/api/game/dev_balance_profile":
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev mode disabled"})
                return
            try:
                ln = int(self.headers.get("Content-Length", "0") or "0")
            except (OSError, UnicodeDecodeError, ValueError):
                ln = 0
            raw = self.rfile.read(ln) if ln > 0 else b""
            try:
                payload = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(400, {"error": "invalid json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            q = parse_qs(urlparse(self.path).query or "")
            slot = (q.get("slot", [""])[0] or "").strip().upper()
            if slot not in ("A", "B", "C"):
                self._send_json(400, {"error": "slot must be A, B, or C"})
                return
            data = payload.get("data") if isinstance(payload, dict) and "data" in payload else payload
            if not isinstance(data, dict):
                self._send_json(400, {"error": "profile must be a JSON object"})
                return
            ok, msg = _validate_balance_payload(data)
            if not ok:
                self._send_json(400, {"error": "invalid balance", "detail": msg})
                return
            profiles_dir = _balance_profiles_dir(require_env=True)
            pth = profiles_dir / f"profile_{slot}.json"
            try:
                pth.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "write failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"ok": True, "slot": slot, "path": str(pth)})
            return

        if path == "/api/game/dev_balance_import":
            # DEV-only: import balance from bundle or raw config; writes to mvp_balance.json.
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev mode disabled"})
                return
            try:
                ln = int(self.headers.get("Content-Length", "0") or "0")
            except (OSError, UnicodeDecodeError, ValueError):
                ln = 0
            raw = self.rfile.read(ln) if ln > 0 else b""
            try:
                payload = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(400, {"error": "invalid json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            data = None
            if isinstance(payload, dict) and "balance" in payload:
                data = payload.get("balance")
            elif isinstance(payload, dict) and "data" in payload:
                data = payload.get("data")
            else:
                data = payload
            if not isinstance(data, dict):
                self._send_json(400, {"error": "balance must be a JSON object"})
                return
            ok, msg = _validate_balance_payload(data)
            if not ok:
                self._send_json(400, {"error": "invalid balance", "detail": msg})
                return
            cfg_path = _balance_override_path(require_env=True)
            try:
                cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "write failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"ok": True, "path": str(cfg_path)})
            return

            return


        try:
            body = self._read_json_body()
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            self._send_json(400, {"error": "bad_request", "detail": str(e)})
            print("[OPS_WARN] game_api service swallowed exception", str(e))
            return

        # P51: allow POST session selection via body.session_id
        try:
            sid = str(body.get("session_id") or "").strip() if isinstance(body, dict) else ""
        except (OSError, UnicodeDecodeError, ValueError):
            sid = ""
        if sid:
            self._request_session_id = sid

        if path == "/api/game/workdir_repair":
            if not self._is_localhost() or not _is_dev_mode():
                self._send_json(403, {"error": "dev_only"})
                return
            if not self._require_admin_token_if_configured():
                self._send_json(403, {"error": "admin_token_required"})
                return
            action = str(body.get("action") or "").strip()
            if action != "cleanup-tmp":
                self._send_json(400, {"error": "unknown_action"})
                return
            wd = Path(self._get_workdir())
            removed: list[str] = []
            for p in wd.rglob("*.tmp"):
                try:
                    if p.is_file():
                        removed.append(str(p.relative_to(wd)).replace("\\", "/"))
                        p.unlink()
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("workdir_cleanup_unlink_failed", str(e))
                    pass
            self._send_json(200, {"ok": True, "action": action, "removed": removed})
            return

        if path == "/api/game/admin/season/reset":
            if not self._require_admin_token_if_configured():
                self._send_json(403, {"error": "admin_token_required"})
                return
            try:
                from aurion_core.audit import AuditLog
                from tools.season_rollover import season_rollover
            except (OSError, UnicodeDecodeError, ValueError):
                self._send_json(500, {"error": "admin_reset_unavailable"})
                return
            wd = Path(self._get_workdir())
            try:
                audit = AuditLog(str(wd))
                audit.record("ADMIN_SEASON_RESET_REQUEST", {"tick": int(self._current_tick())})
                report = season_rollover(wd, apply=True, dry_run=False, reset=True)
                audit.record("ADMIN_SEASON_RESET_APPLIED", {"report": report})
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "admin_reset_failed", "detail": str(e)})
                return
            self._send_json(200, {"ok": True, "report": report})
            return

        
        if path == "/api/game/dev_reset_hero":
            if os.environ.get("AURION_DEV_MODE", "0") != "1":
                self._send_json(403, {"error": "dev_mode_required"})
                return
            if not self._require_admin_token_if_configured():
                self._send_json(403, {"error": "admin_token_required"})
                return
            try:
                body = self._read_json_body()
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(400, {"error": "invalid_json", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            player_id = str((body or {}).get("player_id") or "").strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            # API is projection + command ingestion only. DEV reset is still a truth mutation,
            # so it must be applied by tick via command log (replayable).
            workdir = self._resolve_workdir(urlparse(self.path), player_id=player_id)
            client_request_id = str((body or {}).get("client_request_id") or "").strip()
            if not client_request_id:
                client_request_id = self._stable_id("dev_reset_hero", player_id)
            try:
                out = write_command(
                    workdir,
                    player_id=player_id,
                    command_type="DEV_RESET_HERO",
                    payload={},
                    client_request_id=client_request_id,
                    tick=None,
                )
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(400, {"error": "command_rejected", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(202, {"ok": True, **out})
            return

        # -----------------------------------------------------------------
        # ALPHA expeditions: claim resolved expedition (UX helper)
        # -----------------------------------------------------------------
        if path.startswith("/api/game/expeditions/") and path.endswith("/claim"):
            # This does NOT change the game outcome. It only marks an expedition as claimed
            # so the UI can treat RESOLVED as a one-click loop.
            expedition_id = path[len("/api/game/expeditions/") : -len("/claim")]
            expedition_id = str(expedition_id or "").strip().strip("/")
            player_id = self._resolve_player_id(body)
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = self._tg_guard_player(player_id)
            if guard:
                self._send_json(403, {"error": guard})
                return
            if _is_player_admin_locked(self._get_workdir(), player_id):
                self._send_json(403, {"error": "player_locked"})
                return
            # API must not mutate truth; claiming is a truth change, so enqueue a command.
            workdir = self._resolve_workdir(urlparse(self.path), player_id=player_id)
            client_request_id = str((body or {}).get("client_request_id") or "").strip()
            if not client_request_id:
                client_request_id = self._stable_id("expedition_claim", player_id, expedition_id)
            try:
                out = write_command(
                    workdir,
                    player_id=player_id,
                    command_type="EXPEDITION_CLAIM",
                    payload={"expedition_id": expedition_id},
                    client_request_id=client_request_id,
                    tick=None,
                )
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(400, {"error": "command_rejected", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(202, {"ok": True, "expedition_id": expedition_id, **out})
            return


        if path == "/api/game/happy_path":
            # One-click demo loop (P9). Enqueues existing commands; ticker processes them.
            player_id = self._resolve_player_id(body)
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = self._tg_guard_player(player_id)
            if guard:
                self._send_json(403, {"error": guard})
                return
            if _is_player_admin_locked(self._get_workdir(), player_id):
                self._send_json(403, {"error": "player_locked"})
                return
            rl = _rate_limit(player_id, limit_per_sec=2)
            if rl:
                self._send_json(429, {"error": rl})
                return

            opponent_id = str((body or {}).get("opponent_id") or "web_bob").strip()
            if not opponent_id:
                opponent_id = "web_bob"

            global _HP_SEQ
            run_id = str((body or {}).get("run_id") or "").strip()
            if not run_id:
                _HP_SEQ += 1
                run_id = f"hp_{_HP_SEQ}"

            workdir = self._get_workdir()
            steps = []

            # Ensure both players + village (idempotent)
            try:
                a = ensure_player_and_village(
                    workdir,
                    player_id=str(player_id),
                    player_name=str((body or {}).get("player_name") or "Player"),
                    village_name=str((body or {}).get("village_name") or "Home"),
                    client_request_id=f"{run_id}_ensure_a",
                )
                steps.append({"step": "ensure_a", "result": a})
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "happy_path_failed", "detail": f"ensure_a: {e}"})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            try:
                b = ensure_player_and_village(
                    workdir,
                    player_id=str(opponent_id),
                    player_name="Opponent",
                    village_name="OpponentVille",
                    client_request_id=f"{run_id}_ensure_b",
                )
                steps.append({"step": "ensure_b", "result": b})
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "happy_path_failed", "detail": f"ensure_b: {e}"})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            # If either player had to queue FOUND_VILLAGE at the current tick, we cannot
            # safely enqueue BUILD/TRAIN/ATTACK yet because the villages do not exist until
            # the ticker processes the commands. Return a deterministic "queued" response.
            if not (a.get("noop") is True and b.get("noop") is True):
                self._send_json(200, {
                    "status": "queued",
                    "run_id": run_id,
                    "player_id": str(player_id),
                    "opponent_id": str(opponent_id),
                    "note": "FOUND_VILLAGE queued; wait for ticker to advance at least 1 tick then retry happy_path",
                    "steps": steps,
                })
                return

            # Build + train + attack (village_id will be derived by API writer if missing for BUILD/TRAIN)
            try:
                res = write_command(workdir, str(player_id), "BUILD", {"building": "farm"}, client_request_id=f"{run_id}_build_farm")
                steps.append({"step": "build_farm", "result": res})
            except WriterError as e:
                self._send_json(400, {"error": e.code, "detail": str(e), "step": "build_farm"})
                return
            try:
                res = write_command(workdir, str(player_id), "TRAIN", {"unit": "militia", "count": 5}, client_request_id=f"{run_id}_train_5")
                steps.append({"step": "train_5", "result": res})
            except WriterError as e:
                self._send_json(400, {"error": e.code, "detail": str(e), "step": "train_5"})
                return
            try:
                # For ATTACK we must know from/to villages; pull from status.
                st_a = read_status_summary(workdir, player_id=str(player_id))
                st_b = read_status_summary(workdir, player_id=str(opponent_id))
                from_vid = st_a.get("village_id") or (st_a.get("village") or {}).get("id") if isinstance(st_a.get("village"), dict) else st_a.get("village_id")
                to_vid = st_b.get("village_id") or (st_b.get("village") or {}).get("id") if isinstance(st_b.get("village"), dict) else st_b.get("village_id")
                if not from_vid or not to_vid:
                    raise RuntimeError("missing_village_for_attack")
                res = write_command(
                    workdir,
                    str(player_id),
                    "ATTACK",
                    {"from_village_id": str(from_vid), "to_village_id": str(to_vid), "troops": {"militia": 5}},
                    client_request_id=f"{run_id}_attack",
                )
                steps.append({"step": "attack", "result": res, "from_village_id": str(from_vid), "to_village_id": str(to_vid)})
            except WriterError as e:
                self._send_json(400, {"error": e.code, "detail": str(e), "step": "attack"})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "happy_path_failed", "detail": f"attack: {e}"})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            self._send_json(200, {"status": "ok", "run_id": run_id, "player_id": str(player_id), "opponent_id": str(opponent_id), "steps": steps})
            return

        if path == "/api/game/squads/save":
            player_id = self._resolve_player_id(body)
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            squad = body.get("squad") if isinstance(body, dict) else None
            if not isinstance(squad, dict):
                self._send_json(400, {"error": "missing_squad"})
                return
            name = squad.get("name") or body.get("name")
            troops = squad.get("troops") or squad.get("squad") or squad.get("units") or {}
            tactic = squad.get("tactic") or body.get("tactic") or "raid"
            gear = squad.get("gear") or body.get("gear")
            try:
                hero_id = (body.get('hero_id') if isinstance(body, dict) else None) or (squad.get('hero_id') if isinstance(squad, dict) else None)
                preset = {'name': str(name or ''), 'squad': troops if isinstance(troops, dict) else {}, 'tactic': str(tactic or 'raid'), 'gear': gear if isinstance(gear, list) else []}
                res = upsert_squad(self._get_workdir(), str(player_id), preset, hero_id=str(hero_id) if hero_id else None)
            except ValueError as e:
                self._send_json(400, {"error": "invalid_squad", "detail": str(e)})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "squad_save_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"schema": "squads_save_v1", "ok": True, "result": res})
            return

        if path == "/api/game/squads/delete":
            player_id = self._resolve_player_id(body)
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            guard = self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return
            name = str((body or {}).get("name") or "").strip()
            if not name:
                self._send_json(400, {"error": "missing_name"})
                return
            try:
                hero_id = (body.get('hero_id') if isinstance(body, dict) else None)
                ok = delete_squad(self._get_workdir(), str(player_id), name, hero_id=str(hero_id) if hero_id else None)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "squad_delete_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, {"schema": "squads_delete_v1", "ok": bool(ok)})
            return




        if path == "/api/game/dev/reset_world":
            # Destructive: wipes and re-inits the workdir. Must never be reachable on the
            # public hosted surface. Block whenever public mode is on (proxy-safe: behind the
            # reverse proxy the client IP looks local) or dev mode is off — same intent as the
            # other /dev/* routes. The Classic UI reset button is a local dev tool only.
            if self._is_public_mode() or not _is_dev_mode():
                self._send_json(403, {"error": "dev_only"})
                return
            try:
                body = self._read_json_body()
            except ValueError as e:
                self._send_json(400, {"error": "invalid_json", "detail": str(e)})
                return

            player_id = str(body.get("player_id") or "").strip() or "guest"
            workdir = self._resolve_workdir(u, player_id=player_id)
            try:
                from game.mvp.tick_runner import init_workdir

                wd = Path(workdir)
                wd.mkdir(parents=True, exist_ok=True)
                # deterministic wipe (bounded to inside workdir)
                for fp in sorted(wd.rglob("*"), key=lambda p: p.as_posix(), reverse=True):
                    try:
                        if fp.is_file():
                            fp.unlink()
                        elif fp.is_dir():
                            fp.rmdir()
                    except OSError:
                        # best-effort cleanup; init_workdir will recreate required files.
                        pass

                init_workdir(str(workdir), seed=1, season_length_ticks=1000)
                self._send_json(200, {"ok": True, "schema": "reset_world_result_v1"})
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as e:
                self._send_json(500, {"error": "reset_world_failed", "detail": str(e)})
            return

        if path == "/api/game/dev/tick":
            # DEV-only: advance N ticks immediately (for testing building/dungeon completion).
            if not _is_dev_mode():
                self._send_json(403, {"error": "dev_only"})
                return
            try:
                n = int((parse_qs(u.query).get("n") or ["1"])[0])
                n = max(1, min(n, 50))  # cap at 50 ticks per call
            except (OSError, ValueError, TypeError):
                n = 1
            try:
                from game.mvp.tick_runner import run_tick
                contract_path = Path(_repo_root()) / "game" / "contracts" / "game_contract_v0.json"
                for _ in range(n):
                    run_tick(self._get_workdir(), str(contract_path))
                w = self._load_json("world.json", {})
                self._send_json(200, {"ok": True, "ticks_advanced": n, "tick": int(w.get("tick") or 0)})
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "tick_failed", "detail": str(e)})
            return

        # Quest reward claim (POST/write). Completion is verified HERE (read-only, current state) so a
        # reward is only granted for a genuinely DONE, not-yet-claimed quest — closing the
        # claim-without-completing hole. The grant itself is an in-tick CLAIM_REWARD command (idempotent
        # by quest_id), so the world is mutated only by the tick under its lock — never by this request
        # thread. The raw CLAIM_REWARD command is blocked on /api/game/command, so this is the only claim path.
        if path == "/api/game/quests/claim":
            if self._reject_bad_origin_for_write():
                return
            # `body` was already read once at the top of do_POST (the request body can only be read
            # from the socket once — re-reading it blocks on rfile.read forever). Use the parsed body.
            player_id = str(body.get("player_id") or "").strip()
            quest_id = str(body.get("quest_id") or "").strip()
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not quest_id:
                self._send_json(400, {"error": "missing_quest_id"})
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                from game.mvp.quests_v1 import compute_player_quests, resolve_player_questline
                # Route by prefix: t2_* uses the vs1/v2 tutorial questline picked by world_config;
                # d_* is the Phase C Depths chapter; anything else falls back to legacy open_beta.
                if quest_id.startswith("t2_"):
                    questline = resolve_player_questline(self._get_workdir())
                elif quest_id.startswith("d_"):
                    questline = "depths_v1"
                else:
                    questline = None
                qres = compute_player_quests(self._get_workdir(), player_id=player_id, questline=questline)
                quests = qres.get("quests") if isinstance(qres, dict) else None
                qrow = next((q for q in (quests or []) if isinstance(q, dict) and q.get("id") == quest_id), None)
                if qrow is None:
                    self._send_json(404, {"error": "quest_not_found", "quest_id": quest_id})
                    return
                if qrow.get("claimed") is True:
                    self._send_json(200, {"ok": True, "already_claimed": True, "quest_id": quest_id, "reward": qrow.get("reward") or {}})
                    return
                if qrow.get("done") is not True:
                    self._send_json(400, {"error": "quest_not_complete", "quest_id": quest_id})
                    return
                write_command(
                    workdir=self._get_workdir(),
                    player_id=player_id,
                    command_type="CLAIM_REWARD",
                    payload={"quest_id": quest_id},
                    client_request_id=client_request_id,
                )
                self._send_json(200, {"ok": True, "queued": True, "quest_id": quest_id, "reward": qrow.get("reward") or {}})
            except WriterError as e:
                self._send_json(400, {"error": "claim_write_failed", "detail": str(e)})
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "quest_claim_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
            return

        if path == "/api/game/command":
            player_id = self._resolve_player_id(body)
            cmd_type = str(body.get("type") or "")
            payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if self._reject_bad_origin_for_write():
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                ip = str(self.client_address[0] or "")
            except (OSError, UnicodeDecodeError, ValueError):
                ip = "ip"

            # Loopback traffic is used by local dev + CI tests (start_game_api_server).
            # For loopback we must never reject gameplay commands with 429.
            is_loopback = (ip == "127.0.0.1") or ip.startswith("127.") or (ip == "::1")

            if not is_loopback:
                rl_ip = _rate_limit_window(f"ipw_cmd:{ip}", limit=300, window_seconds=60)
                if rl_ip:
                    self._send_json(429, {"error": rl_ip})
                    return
            guard = self._tg_guard_player(player_id)
            if guard:
                self._send_json(403, {"error": guard})
                return
            if _is_player_admin_locked(self._get_workdir(), player_id):
                self._send_json(403, {"error": "player_locked"})
                return
            if not is_loopback:
                rl = _rate_limit(player_id)
                if rl:
                    self._send_json(429, {"error": rl})
                    return
                rl_w = _rate_limit_window(f"cmd:{player_id}", limit=200, window_seconds=300)
                if rl_w:
                    self._send_json(429, {"error": rl_w})
                    return
            if not cmd_type:
                self._send_json(400, {"error": "missing_type"})
                return

            # CLAIM_REWARD is granted only via /api/game/quests/claim, which verifies the quest is
            # genuinely complete + unclaimed before enqueuing it. Block the raw command so a client
            # can't enqueue it directly and collect a reward without completing the quest.
            if cmd_type == "CLAIM_REWARD":
                self._send_json(403, {"error": "use_quests_claim_endpoint", "hint": "POST /api/game/quests/claim"})
                return

            # Anti-abuse: cap ATTACK submissions per hour (process-local).
            # This is intentionally an API-layer guard (not game logic) so it
            # does not affect determinism or replay correctness.
            if cmd_type == "ATTACK":
                rl2 = _rate_limit_window(f"attack:{player_id}", limit=60, window_seconds=3600)
                if rl2:
                    self._send_json(429, {"error": rl2})
                    return

            
            # NPC farm loop: enforce camp cooldown (API-layer guard)
            if cmd_type == "ATTACK":
                try:
                    to_vid = str(payload.get("to_village_id") or "").strip()
                    if to_vid:
                        vdoc = self._load_json("villages.json", {"schema":"villages_v0","villages":{}})
                        vmap = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}
                        vdst = vmap.get(to_vid) if isinstance(vmap, dict) else None
                        owner = str((vdst or {}).get("owner_id") or "") if isinstance(vdst, dict) else ""
                        if owner.startswith("npc_"):
                            w = self._load_world()
                            cur_tick = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
                            st = _load_npc_state(self._get_workdir())
                            camps = (st.get("camps") or {}) if isinstance(st, dict) else {}
                            cst = camps.get(to_vid) if isinstance(camps, dict) else None
                            cd = int((cst or {}).get("cooldown_until_tick") or 0) if isinstance(cst, dict) else 0
                            if cd > 0 and cd > cur_tick:
                                self._send_json(400, {"error": "npc_cooldown", "cooldown_until_tick": int(cd), "tick": int(cur_tick)})
                                return
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("npc_cooldown_check_failed", str(e))
                    pass



            # PvP rails (prep only): newbie protection for player-vs-player ATTACK.
            # Blocks PvP when either attacker or defender is still protected.
            # NPC attacks are unaffected.
            if cmd_type == "ATTACK":
                try:
                    to_vid = str(payload.get("to_village_id") or "").strip()
                    if to_vid:
                        vdoc = self._load_json("villages.json", {"schema":"villages_v0","villages":{}})
                        vmap = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}
                        vdst = vmap.get(to_vid) if isinstance(vmap, dict) else None
                        owner = str((vdst or {}).get("owner_id") or "") if isinstance(vdst, dict) else ""
                        if owner and (not owner.startswith("npc_")) and owner != str(player_id):
                            w = self._load_world()
                            cur_tick = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
                            pdoc = self._load_json("players.json", {"schema":"players_v0","players":{}})
                            pm = (pdoc.get("players") or {}) if isinstance(pdoc, dict) else {}
                            arec = pm.get(str(player_id)) if isinstance(pm, dict) else None
                            drec = pm.get(str(owner)) if isinstance(pm, dict) else None
                            ap = int((arec or {}).get("protection_until_tick") or 0) if isinstance(arec, dict) else 0
                            dp = int((drec or {}).get("protection_until_tick") or 0) if isinstance(drec, dict) else 0
                            if (ap and cur_tick < ap) or (dp and cur_tick < dp):
                                until = 0
                                if dp and cur_tick < dp:
                                    until = int(dp)
                                if ap and cur_tick < ap:
                                    until = int(max(until, ap))
                                self._send_json(400, {
                                    "error": "pvp_protected",
                                    "reason_code": "pvp_protected",
                                    "tick": int(cur_tick),
                                    "protection_until_tick": int(until),
                                    "attacker_protection_until_tick": int(ap),
                                    "defender_protection_until_tick": int(dp),
                                })
                                return
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("pvp_protection_check_failed", str(e))
                    pass


            # PvP v0 (controlled experiment, API-layer): cooldown + per-day per-target cap.
            # Enabled only when AURION_PVP_EXPERIMENT=1.
            if cmd_type == "ATTACK":
                try:
                    enabled = str(os.environ.get("AURION_PVP_EXPERIMENT") or "").strip() in ("1","true","TRUE","yes","YES","on","ON")
                    if enabled:
                        # Optional rollout: require attacker to be whitelisted.
                        # Set AURION_PVP_WHITELIST=1 to enable.
                        wll = str(os.environ.get("AURION_PVP_WHITELIST") or "").strip() in ("1","true","TRUE","yes","YES","on","ON")
                        if wll:
                            pdoc2 = self._load_json("players.json", {"schema":"players_v0","players":{}})
                            pm2 = (pdoc2.get("players") or {}) if isinstance(pdoc2, dict) else {}
                            arec2 = pm2.get(str(player_id)) if isinstance(pm2, dict) else None
                            if not (isinstance(arec2, dict) and bool(arec2.get("pvp_enabled"))):
                                self._send_json(403, {"error": "pvp_not_whitelisted"})
                                return

                        to_vid = str(payload.get("to_village_id") or "").strip()
                        if to_vid:
                            vdoc = self._load_json("villages.json", {"schema":"villages_v0","villages":{}})
                            vmap = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}
                            vdst = vmap.get(to_vid) if isinstance(vmap, dict) else None
                            owner = str((vdst or {}).get("owner_id") or "") if isinstance(vdst, dict) else ""
                            if owner and (not owner.startswith("npc_")) and owner != str(player_id):
                                w = self._load_world()
                                cur_tick = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
                                day_len = 1000
                                day = int(cur_tick) // int(day_len) if day_len > 0 else 0

                                guard_p = Path(self._get_workdir()) / "pvp_guard.json"
                                try:
                                    gd = json.loads(guard_p.read_text(encoding="utf-8")) if guard_p.exists() else {"schema":"pvp_guard_v0","day": day, "pairs": {}, "target_cd": {}}
                                except (OSError, UnicodeDecodeError, ValueError):
                                    gd = {"schema":"pvp_guard_v0","day": day, "pairs": {}, "target_cd": {}}
                                if not isinstance(gd, dict):
                                    gd = {"schema":"pvp_guard_v0","day": day, "pairs": {}, "target_cd": {}}
                                if int(gd.get("day") or 0) != int(day):
                                    gd["day"] = int(day)
                                    gd["pairs"] = {}
                                pairs = gd.get("pairs") if isinstance(gd.get("pairs"), dict) else {}
                                tcd = gd.get("target_cd") if isinstance(gd.get("target_cd"), dict) else {}
                                gd["pairs"] = pairs
                                gd["target_cd"] = tcd

                                # target cooldown
                                cd_rec = tcd.get(owner) if isinstance(tcd.get(owner), dict) else {}
                                until = int(cd_rec.get("until_tick") or 0) if isinstance(cd_rec, dict) else 0
                                if until and int(cur_tick) < int(until):
                                    self._send_json(400, {"error": "pvp_target_cooldown", "tick": int(cur_tick), "target": owner, "cooldown_until_tick": int(until)})
                                    return

                                # per-day per-pair cap
                                pair_key = f"{player_id}|{owner}"
                                cnt = int(pairs.get(pair_key) or 0)
                                limit = 5
                                if cnt >= limit:
                                    self._send_json(400, {"error": "pvp_daily_pair_limit", "tick": int(cur_tick), "day": int(day), "pair": pair_key, "limit": int(limit)})
                                    return

                                # apply lock state
                                pairs[pair_key] = int(cnt) + 1
                                tcd[owner] = {"until_tick": int(cur_tick) + 200, "by": str(player_id), "set_tick": int(cur_tick)}

                                # save atomic
                                try:
                                    tmp = guard_p.with_suffix(".tmp")
                                    tmp.write_text(canonical_dumps(gd), encoding="utf-8")
                                    tmp.replace(guard_p)
                                except (OSError, UnicodeDecodeError, ValueError) as e:
                                    ops_warn("guard_file_write_failed", str(e))
                                    pass

                                # activity
                                try:
                                    from game.mvp.activity import append_event
                                    append_event(self._get_workdir(), event_type="pvp_attack_submitted", tick=int(cur_tick), player_id=str(player_id), targets=[owner], payload={"to_village_id": to_vid, "defender_id": owner})
                                except (OSError, UnicodeDecodeError, ValueError) as e:
                                    ops_warn("pvp_attack_submitted_event_failed", str(e))
                                    pass
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    ops_warn("pvp_attack_check_failed", str(e))
                    pass
            # Anti-abuse v2: cap commands per tick per player (API-layer)
            try:
                w = self._load_world()
                cur_tick = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
                cmds_p = Path(self._get_workdir()) / "commands.jsonl"
                if cmds_p.exists():
                    n = 0
                    for line in cmds_p.read_text(encoding="utf-8").splitlines()[-4000:]:
                        if '"player_id"' not in line:
                            continue
                        if f'"player_id": "{player_id}"' in line and f'"tick": {cur_tick}' in line:
                            n += 1
                    if n >= 20:
                        self._send_json(429, {"error": "command_spam", "tick": int(cur_tick), "limit": 20})
                        return
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("command_spam_check_failed", str(e))
                pass

            # Anti-abuse v2: cap build/train queue length
            try:
                if cmd_type in ("BUILD", "TRAIN"):
                    s = read_status_summary(self._get_workdir(), player_id=player_id)
                    vid = s.get("village_id")
                    v = (s.get("village") or {}) if isinstance(s.get("village"), dict) else {}
                    bq = v.get("build_queue") if isinstance(v.get("build_queue"), list) else []
                    bactive = v.get("build_active") if isinstance(v.get("build_active"), dict) else None
                    tq = v.get("train_queue") if isinstance(v.get("train_queue"), list) else []
                    if cmd_type == "BUILD" and (len(bq) + (1 if bactive is not None else 0)) >= 12:
                        self._send_json(429, {"error": "build_queue_full", "limit": 12, "village_id": vid})
                        return
                    if cmd_type == "TRAIN" and len(tq) >= 12:
                        self._send_json(429, {"error": "train_queue_full", "limit": 12, "village_id": vid})
                        return
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("train_queue_check_failed", str(e))
                pass
            # Compatibility: early UI contracts used payload.building for
            # VILLAGE_UPGRADE_START. Canonical command truth uses building_id.
            if cmd_type == "VILLAGE_UPGRADE_START" and "building_id" not in payload and "building" in payload:
                payload = dict(payload)
                payload["building_id"] = str(payload.get("building") or "")

            # Convenience: if client did not specify village_id for BUILD/TRAIN,
            # derive it deterministically from the player's current status.
            if cmd_type in ("BUILD", "TRAIN") and "village_id" not in payload:
                try:
                    s = read_status_summary(self._get_workdir(), player_id=player_id)
                    vid = s.get("village_id")
                    if isinstance(vid, str) and vid.strip():
                        payload = dict(payload)
                        payload["village_id"] = vid.strip()
                except (OSError, UnicodeDecodeError, ValueError):
                    # Leave payload unchanged; engine will reject if village_id is required.
                    pass
            try:
                res = write_command(
                    workdir=self._get_workdir(),
                    player_id=player_id,
                    command_type=cmd_type,
                    payload=payload,
                    client_request_id=client_request_id,
                )
            except WriterError as e:
                # Player-facing rejected commands still need a Last Action Report.
                # This keeps 400 responses observable without mutating truth.
                try:
                    _lar_dir = Path(self._get_workdir()) / "reports"
                    _lar_dir.mkdir(parents=True, exist_ok=True)
                    _lar_name = _last_action_report_filename(str(player_id))
                    _lar_doc = {
                        "schema": "last_action_report_v1",
                        "ok": False,
                        "status": "error",
                        "action_type": str(cmd_type),
                        "player_id": str(player_id),
                        "tick": int((self._load_world().get("tick") or 0) if isinstance(self._load_world(), dict) else 0),
                        "summary": f"{cmd_type} rejected: {e.code}",
                        "reason_code": str(e.code),
                        "reason_text": str(e),
                        "next_hint": "Check the reason code, adjust the command payload, then retry.",
                        "state_delta": {},
                    }
                    (_lar_dir / _lar_name).write_text(
                        json.dumps(_lar_doc, sort_keys=True, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                except (OSError, ValueError, TypeError) as lar_exc:
                    self._send_json(400, {"error": e.code, "detail": str(e), "last_action_report_written": False, "last_action_report_error": f"{type(lar_exc).__name__}: {lar_exc}"})
                    return
                self._send_json(400, {"error": e.code, "detail": str(e), "summary": f"{cmd_type} rejected: {e.code}", "reason_code": str(e.code), "next_hint": "Check the reason code, adjust the command payload, then retry.", "state_delta": {}, "last_action_report_written": True})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "write_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            # activity: quest claimed (logged when CLAIM_REWARD is submitted)
            try:
                if cmd_type == "CLAIM_REWARD":
                    from game.mvp.activity import append_event
                    qt = int(res.get("tick") or 0) if isinstance(res, dict) else 0
                    qid = str(payload.get("quest_id") or "").strip()
                    append_event(self._get_workdir(), event_type="quest_claimed", tick=qt, player_id=str(player_id), payload={"quest_id": qid})
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("quest_claimed_event_failed", str(e))
                pass

            # Local play ergonomics: optionally apply one deterministic tick immediately
            # after writing the command so the UI sees reports/changes without requiring
            # a separate tick runner process.
            #
            # This is OFF by default to keep API semantics stable for CI/tests.
            try:
                auto = str(os.environ.get("AURION_AUTOTICK_ON_COMMAND") or "").strip() in ("1", "true", "TRUE", "yes", "YES", "on", "ON")
            except (OSError, UnicodeDecodeError, ValueError):
                auto = False
            if auto:
                try:
                    from game.mvp.tick_runner import run_tick

                    contract_path = Path(_repo_root()) / "game" / "contracts" / "game_contract_v0.json"
                    run_tick(self._get_workdir(), str(contract_path))
                    # Surface a minimal hint for the client.
                    if isinstance(res, dict):
                        res = dict(res)
                        res["auto_tick_applied"] = True
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError):
                    # Fail-closed: do not crash the command endpoint.
                    # The player can still advance by external tick runner/dev tools.
                    if isinstance(res, dict):
                        res = dict(res)
                        res["auto_tick_applied"] = False

            # 618/624: persist last action; surface write result in response (no silent failures)
            _lar_error = None
            try:
                _lar_dir = Path(self._get_workdir()) / "reports"
                _lar_dir.mkdir(parents=True, exist_ok=True)
                _lar_name = _last_action_report_filename(str(player_id))
                _lar_doc = dict(res) if isinstance(res, dict) else {"ok": False}
                _lar_doc.setdefault("action_type", cmd_type)
                _lar_doc.setdefault("player_id", str(player_id))
                _lar_doc.setdefault("tick", int(_lar_doc.get("tick") or 0))
                _lar_doc.setdefault("status", "ok" if _lar_doc.get("ok") is not False else "error")
                _lar_doc.setdefault("summary", f"{cmd_type} submitted")
                _lar_doc.setdefault("reason_code", str(_lar_doc.get("reason_code") or ""))
                _lar_doc.setdefault("next_hint", "Open reports or continue advancing ticks.")
                _lar_doc.setdefault("state_delta", {})
                _player_copy = build_last_action_player_copy(
                    action_type=str(cmd_type),
                    existing_summary=_lar_doc.get("summary"),
                    existing_next_hint=_lar_doc.get("next_hint"),
                    reason_code=_lar_doc.get("reason_code"),
                    state_delta=_lar_doc.get("state_delta"),
                    command_payload=payload,
                )
                _lar_doc["summary"] = str(_player_copy["summary"])
                _lar_doc["next_hint"] = str(_player_copy["next_hint"])
                _lar_doc["reason_code"] = str(_player_copy["reason_code"])
                _lar_doc["state_delta"] = dict(_player_copy["state_delta"])
                _lar_doc["player_copy_version"] = str(_player_copy["schema"])
                (_lar_dir / _lar_name).write_text(
                    json.dumps(_lar_doc, sort_keys=True, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
            except (OSError, ValueError, TypeError) as exc:
                _lar_error = f"{type(exc).__name__}: {exc}"

            if isinstance(res, dict):
                res = dict(res)
                if _lar_error:
                    res["last_action_report_written"] = False
                    res["last_action_report_error"] = _lar_error
                else:
                    res["last_action_report_written"] = True

            self._send_json(200, res)
            return

        if path == "/api/game/register":
            # Identity:
            # - Local dev/tests (127.0.0.1): accept explicit player_id in body.
            # - Telegram WebApp: derive from verified user id when available.
            explicit_pid = str((body.get("player_id") if isinstance(body, dict) else "") or "").strip()
            if explicit_pid and self.client_address[0] == "127.0.0.1":
                player_id = explicit_pid
            else:
                player_id = self._resolve_player_id(body)
                if not player_id:
                    self._send_json(403, {"error": "unauthorized"})
                    return
                guard = self._tg_guard_player(player_id)
                if guard:
                    self._send_json(403, {"error": guard})
                    return

            if _is_player_admin_locked(self._get_workdir(), player_id):
                self._send_json(403, {"error": "player_locked"})
                return

            # Accept both legacy field "nickname" and newer "player_name".
            nickname = str((body.get("player_name") if body.get("player_name") is not None else body.get("nickname")) or "").strip()
            village_name = str(body.get("village_name") or "").strip()
            faction_id = str(body.get("faction_id") or "").strip()
            x = None
            y = None
            try:
                xr = body.get("x") if isinstance(body, dict) else None
                yr = body.get("y") if isinstance(body, dict) else None
                x = int(xr) if xr is not None else None
                y = int(yr) if yr is not None else None
            except (OSError, UnicodeDecodeError, ValueError, TypeError):
                x = None
                y = None

            # Belief tests omit x/y: pick a deterministic next spawn when missing.
            if x is None or y is None:
                try:
                    sx, sy = _beta_next_spawn(self._get_workdir(), count=1, commit=True)[0]
                    x = int(sx)
                    y = int(sy)
                except (OSError, UnicodeDecodeError, ValueError, TypeError, IndexError) as e:
                    self._send_json(500, {"error": "spawn_failed", "detail": str(e)})
                    return

            # v12: optionally route register through the command log (truth is changed only by tick).
            # Default remains legacy direct-write for backwards compatibility unless explicitly enabled.
            try:
                as_cmd = str(os.environ.get("AURION_REGISTER_AS_COMMAND") or "").strip() in ("1", "true", "TRUE", "yes", "YES", "on", "ON")
            except (OSError, UnicodeDecodeError, ValueError):
                as_cmd = False
            if as_cmd:
                client_request_id = str(body.get("client_request_id") or "").strip() or None
                payload = {
                    "nickname": nickname,
                    "village_name": village_name,
                    "faction_id": faction_id,
                    "x": int(x),
                    "y": int(y),
                }
                try:
                    res = write_command(
                        workdir=self._get_workdir(),
                        player_id=player_id,
                        command_type="REGISTER",
                        payload=payload,
                        client_request_id=client_request_id,
                    )
                    self._send_json(200, {"ok": True, "mode": "command", **(res if isinstance(res, dict) else {})})
                    return
                except WriterError as e:
                    self._send_json(400, {"error": e.code, "detail": str(e)})
                    return
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    self._send_json(500, {"error": "write_failed", "detail": str(e)})
                    print("[OPS_WARN] game_api service swallowed exception", str(e))
                    return
            if not nickname:
                self._send_json(400, {"error": "missing_nickname"})
                return
            if not village_name:
                self._send_json(400, {"error": "missing_village_name"})
                return

            # Backwards-compatible default: if faction_id not provided, fall back to factions_v1 default.
            if not faction_id:
                try:
                    factions = self._load_json("factions_v1.json", {})
                    if isinstance(factions, dict):
                        faction_id = str(factions.get("default") or "ferrogoth").strip() or "ferrogoth"
                except (OSError, UnicodeDecodeError, ValueError):
                    faction_id = "ferrogoth"

            # Minimal refactor for audit/proof: registration is applied by tick via REGISTER command.
            meta = self._load_json("world_meta.json", {"schema": "world_meta_v1", "world_seed": "1", "next_village_seq": 1, "map_radius": 10})
            map_radius = int((meta.get("map_radius", 10) or 10) if isinstance(meta, dict) else 10)
            if abs(int(x)) > map_radius or abs(int(y)) > map_radius:
                self._send_json(400, {"error": "spawn_out_of_bounds", "map_radius": map_radius, "x": int(x), "y": int(y)})
                return
            payload = {"nickname": nickname, "village_name": village_name, "faction_id": faction_id, "x": int(x), "y": int(y)}

            # client_request_id is required for the normal async/register flow (prod/telegram).
            # Some belief-style tests omit it; for those we derive a deterministic id and apply
            # the tick immediately so the player sees the created village right away.
            client_request_id = str((body.get("client_request_id") if isinstance(body, dict) else "") or "").strip()
            immediate_apply = False
            if not client_request_id:
                import hashlib
                seed = f"{player_id}|{nickname}|{village_name}|{int(x)}|{int(y)}"
                client_request_id = "cr_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]
                immediate_apply = True

            try:
                res = write_command(
                    workdir=self._get_workdir(),
                    player_id=player_id,
                    command_type="REGISTER",
                    payload=payload,
                    client_request_id=client_request_id,
                )
            except WriterError as e:
                self._send_json(400, {"error": "write_failed", "detail": str(e)})
                return

            if immediate_apply:
                # Apply immediately for local belief tests.
                try:
                    from game.mvp.tick_runner import run_tick
                    run_tick(self._get_workdir(), "")
                except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    self._send_json(500, {"error": "register_tick_failed", "detail": str(e)})
                    return
                s = read_status_summary(self._get_workdir(), player_id=player_id)
                village_id = str(s.get("village_id") or "")
                self._send_json(200, {"ok": True, "player_id": player_id, "village_id": village_id, "client_request_id": client_request_id})
                return

            # Normal flow: command enqueued, applied by ticker.
            self._send_json(202, {"status": "queued", "player_id": player_id, "client_request_id": client_request_id, "writer": res})
            return

        # Quick actions for beta UX (thin wrappers around command stream)
        if path.startswith("/api/game/quick/"):
            from clients.game_api.quick_actions_route import handle_quick_post
            handle_quick_post(self, path, u, body); return

        if path == "/api/dao/propose":
            if vs_is_hidden(Path(self._get_workdir()), "dao"):
                self._send_json(403, {"error": "disabled_by_vertical_slice", "surface": "dao"})
                return
            # Body: {created_by, type, payload, client_request_id?}
            created_by = str(body.get("created_by") or self._resolve_player_id(body) or "")
            p_type = str(body.get("type") or "")
            payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
            if not created_by:
                self._send_json(400, {"error": "missing_created_by"})
                return
            guard = self._tg_guard_player(created_by)
            if guard:
                self._send_json(403, {"error": guard})
                return
            rl = _rate_limit(created_by)
            if rl:
                self._send_json(429, {"error": rl})
                return
            if not p_type:
                self._send_json(400, {"error": "missing_type"})
                return
            cmd_payload = {"type": p_type, "payload": payload}
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            try:
                res = write_command(
                    workdir=self._get_workdir(),
                    player_id=created_by,
                    command_type="DAO_PROPOSE",
                    payload=cmd_payload,
                    client_request_id=client_request_id,
                )
            except WriterError as e:
                # Player-facing rejected commands still need a Last Action Report.
                # This keeps 400 responses observable without mutating truth.
                try:
                    _lar_dir = Path(self._get_workdir()) / "reports"
                    _lar_dir.mkdir(parents=True, exist_ok=True)
                    _lar_name = _last_action_report_filename(str(player_id))
                    _lar_doc = {
                        "schema": "last_action_report_v1",
                        "ok": False,
                        "status": "error",
                        "action_type": str(cmd_type),
                        "player_id": str(player_id),
                        "tick": int((self._load_world().get("tick") or 0) if isinstance(self._load_world(), dict) else 0),
                        "summary": f"{cmd_type} rejected: {e.code}",
                        "reason_code": str(e.code),
                        "reason_text": str(e),
                        "next_hint": "Check the reason code, adjust the command payload, then retry.",
                        "state_delta": {},
                    }
                    (_lar_dir / _lar_name).write_text(
                        json.dumps(_lar_doc, sort_keys=True, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                except (OSError, ValueError, TypeError) as lar_exc:
                    self._send_json(400, {"error": e.code, "detail": str(e), "last_action_report_written": False, "last_action_report_error": f"{type(lar_exc).__name__}: {lar_exc}"})
                    return
                self._send_json(400, {"error": e.code, "detail": str(e), "summary": f"{cmd_type} rejected: {e.code}", "reason_code": str(e.code), "next_hint": "Check the reason code, adjust the command payload, then retry.", "state_delta": {}, "last_action_report_written": True})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "write_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            self._send_json(200, res)
            return

        if path == "/api/dao/vote":
            if vs_is_hidden(Path(self._get_workdir()), "dao"):
                self._send_json(403, {"error": "disabled_by_vertical_slice", "surface": "dao"})
                return
            # Body: {proposal_id, vote, voter, client_request_id?}
            voter = str(body.get("voter") or self._resolve_player_id(body) or "")
            proposal_id = str(body.get("proposal_id") or "")
            vote = str(body.get("vote") or "")
            if not voter:
                self._send_json(400, {"error": "missing_voter"})
                return
            guard = self._tg_guard_player(voter)
            if guard:
                self._send_json(403, {"error": guard})
                return
            rl = _rate_limit(voter)
            if rl:
                self._send_json(429, {"error": rl})
                return
            if not proposal_id:
                self._send_json(400, {"error": "missing_proposal_id"})
                return
            if vote not in ("yes", "no"):
                self._send_json(400, {"error": "invalid_vote"})
                return
            cmd_payload = {"proposal_id": proposal_id, "vote": vote}
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            try:
                res = write_command(
                    workdir=self._get_workdir(),
                    player_id=voter,
                    command_type="DAO_VOTE",
                    payload=cmd_payload,
                    client_request_id=client_request_id,
                )
            except WriterError as e:
                # Player-facing rejected commands still need a Last Action Report.
                # This keeps 400 responses observable without mutating truth.
                try:
                    _lar_dir = Path(self._get_workdir()) / "reports"
                    _lar_dir.mkdir(parents=True, exist_ok=True)
                    _lar_name = _last_action_report_filename(str(player_id))
                    _lar_doc = {
                        "schema": "last_action_report_v1",
                        "ok": False,
                        "status": "error",
                        "action_type": str(cmd_type),
                        "player_id": str(player_id),
                        "tick": int((self._load_world().get("tick") or 0) if isinstance(self._load_world(), dict) else 0),
                        "summary": f"{cmd_type} rejected: {e.code}",
                        "reason_code": str(e.code),
                        "reason_text": str(e),
                        "next_hint": "Check the reason code, adjust the command payload, then retry.",
                        "state_delta": {},
                    }
                    (_lar_dir / _lar_name).write_text(
                        json.dumps(_lar_doc, sort_keys=True, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                except (OSError, ValueError, TypeError) as lar_exc:
                    self._send_json(400, {"error": e.code, "detail": str(e), "last_action_report_written": False, "last_action_report_error": f"{type(lar_exc).__name__}: {lar_exc}"})
                    return
                self._send_json(400, {"error": e.code, "detail": str(e), "summary": f"{cmd_type} rejected: {e.code}", "reason_code": str(e.code), "next_hint": "Check the reason code, adjust the command payload, then retry.", "state_delta": {}, "last_action_report_written": True})
                return
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "write_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            self._send_json(200, res)
            return


        # Weekly Rewards v1 claim endpoint (POST)
        if path == "/api/game/weekly/claim":
            if self._reject_bad_origin_for_write():
                return
            # do_POST already parsed JSON into `body` earlier fix. This endpoint
            # is located late in the dispatcher, so re-reading rfile would
            # consume an empty stream and crash the handler.
            data = body if isinstance(body, dict) else {}
            player_id = str((data.get("player_id") or "")).strip()
            client_request_id = str((data.get("client_request_id") or "")).strip()
            if not player_id:
                self._send_json(400, {"error": "missing_player_id"})
                return
            if not client_request_id:
                self._send_json(400, {"error": "missing_client_request_id"})
                return
            guard = self._tg_guard_player(player_id)
            if guard:
                self._send_json(403, {"error": guard})
                return
            if not self._require_session_for_write(player_id):
                self._send_json(403, {"error": "unauthorized"})
                return
            try:
                from game.mvp.weekly_rewards_v1 import claim_weekly_reward

                res = claim_weekly_reward(
                    self._get_workdir(),
                    player_id=player_id,
                    client_request_id=client_request_id,
                )
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, ImportError) as e:
                self._send_json(500, {"error": "weekly_claim_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return
            self._send_json(200, res)
            return


        if path == "/api/game/doctor":
            # Read-only health checklist for support/debug.
            q = parse_qs(u.query or "")
            player_id = (q.get("player_id") or [""])[0]
            if not player_id:
                try:
                    uid = self._get_verified_tg_user_id()
                except (OSError, UnicodeDecodeError, ValueError):
                    uid = None
                if uid is not None:
                    player_id = player_id_from_telegram_user(int(uid))
                else:
                    self._send_json(400, {"error": "missing_player_id"})
                    return
            guard = None if self._is_internal_local_bot() else self._tg_guard_player(str(player_id))
            if guard:
                self._send_json(403, {"error": guard})
                return

            workdir = self._resolve_workdir(u, player_id=str(player_id))
            try:
                st = read_status_summary(workdir=workdir, player_id=str(player_id))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                self._send_json(500, {"error": "status_failed", "detail": str(e)})
                print("[OPS_WARN] game_api service swallowed exception", str(e))
                return

            world = (st or {}).get("world") or {}
            tick = int(world.get("tick") or 0)
            frozen = bool(world.get("frozen") or False)
            proof = world.get("proof_hash") or world.get("proof") or None

            # queues sanity
            sane = True
            issues = []
            qx = (st or {}).get("queues") or {}
            for qname in ("build", "train"):
                for job in (qx.get(qname) or []):
                    try:
                        a = int(job.get("started_tick") or job.get("start_tick") or 0)
                        b = int(job.get("ready_tick") or job.get("finish_tick") or job.get("complete_tick") or 0)
                        if b and a and b < a:
                            sane = False
                            issues.append(f"{qname}: ready_tick < started_tick")
                    except (OSError, UnicodeDecodeError, ValueError):
                        sane = False
                        issues.append(f"{qname}: invalid tick fields")

            # events file quick check + last rejects
            ev_path = Path(workdir) / "events.jsonl"
            ev_ok = ev_path.exists()
            last_rejects = []
            if ev_ok:
                try:
                    lines = ev_path.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
                    for ln in lines:
                        try:
                            o = json.loads(ln)
                        except (OSError, UnicodeDecodeError, ValueError):
                            continue
                        if isinstance(o, dict) and o.get("type") == "COMMAND_REJECTED":
                            last_rejects.append(o)
                    last_rejects = last_rejects[-5:]
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    issues.append(f"events_read_failed: {e}")

            payload = {
                "ok": True,
                "world": {"tick": tick, "frozen": frozen, "seed": world.get("seed"), "proof_hash": proof},
                "checks": {
                    "tick_present": tick >= 0,
                    "frozen": frozen,
                    "proof_present": bool(proof),
                    "queues_sane": sane,
                    "events_file_exists": ev_ok,
                },
                "issues": issues,
                "last_rejects": last_rejects,
            }
            self._send_json(200, payload)
            return

        self._send_json(404, {"error": "not_found", "path": path})
        return


class _ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    # Windows SO_REUSEADDR lets a SECOND socket bind an actively listening
    # port and silently steal its traffic (parallel test runs did exactly
    # that) — bind exclusively there; POSIX keeps SO_REUSEADDR for fast
    # restarts, where it has the intended TIME_WAIT-only meaning.
    allow_reuse_address = (os.name != "nt")
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _csp_header_for_html_bytes(html_bytes: bytes) -> str:
    """Return the Content-Security-Policy for served HTML.

    We deliberately use a relaxed, *stable* CSP for the local dev/test server.

    Why:
    - The Playwright smoke test depends on inline bootstrapping (guest start + UI init)
      always executing.
    - Hash-based CSP is fragile across platforms and editor/newline conversions (CRLF vs LF)
      and tends to create "works on my machine" failures.

    Security model note:
    - This UI is served by a local, ephemeral dev server.
    - We still restrict network access to same-origin via connect-src 'self'.

    If/when you need a strict CSP for production, add a separate prod-serving profile;
    keep this relaxed policy for deterministic tests.
    """

    return (
        "default-src 'self'; "
        "img-src 'self' data:; "
        "font-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'self'"
    )


def create_server(cfg: _ServerConfig, host: str = "127.0.0.1", port: int = 8098) -> Tuple[_ThreadingTCPServer, int]:
    def handler(*args: Any, **kwargs: Any):
        return _GameAPIHandler(*args, cfg=cfg, **kwargs)

    httpd = _ThreadingTCPServer((host, int(port)), handler)
    actual_port = int(httpd.server_address[1])
    return httpd, actual_port


def main() -> int:
    ap = argparse.ArgumentParser(description="Aurion Game API (zero deps)")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--host", type=str, default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8098)
    ap.add_argument(
        "--web-root",
        type=str,
        default="",
        help="Serve Web UI static files (same UI as Telegram Mini App).",
    )
    args = ap.parse_args()

    web_root = Path(args.web_root).resolve() if str(args.web_root).strip() else None
    cfg = _ServerConfig(workdir=args.workdir, web_root=web_root)
    host = str(args.host).strip() or "127.0.0.1"
    httpd, actual_port = create_server(cfg, host=host, port=int(args.port))
    with httpd:
        if cfg.web_root is not None:
            print(f"Web UI:   http://{host}:{actual_port}/")
        print(f"Game API: http://{host}:{actual_port}/api/health")
        httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
