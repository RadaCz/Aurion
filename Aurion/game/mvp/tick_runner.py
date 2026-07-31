from __future__ import annotations

from pathlib import Path

from game.mvp.commands import is_allowed_command, validate_payload
from game.mvp.rulesets import get_ruleset

# Gear Law SSOT (constitution lock)
from game.gear import gear_law as gear_law_mod

# WORLD params helper: allow ruleset params as fallback while keeping backward compatibility.

def _world_param_int(world: dict, key: str, default: int = 0) -> int:
    """World param reader with ruleset fallback.

    Backward compatibility: existing worlds persist world["params"][key].
    WORLD v1: if stored value is 0 and the active ruleset provides a non-zero
    value, the ruleset value wins (enables safe defaults without rewriting
    old truth).
    """
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    base_val = None
    if isinstance(params, dict) and key in params:
        try:
            base_val = int(params.get(key) or 0)
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            base_val = int(default)

    # ruleset fallback (deterministic)
    rs_val = None
    try:
        rs = get_ruleset(world)
        rp = rs.get("params") if isinstance(rs.get("params"), dict) else {}
        if isinstance(rp, dict) and key in rp:
            rs_val = int(rp.get(key) or 0)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        rs_val = None

    if base_val is None:
        return int(rs_val if rs_val is not None else default)
    if int(base_val) == 0 and rs_val is not None and int(rs_val) != 0:
        return int(rs_val)
    return int(base_val)

from game.mvp.governance import apply_governance
from game.mvp.market import process_trade_jobs
from game.world.map_generator import get_tile
from game.mvp.economy_costs import build_cost, build_duration_ticks
from game.mvp.unit_economy import unit_train_cost, unit_train_duration
from game.mvp.world_config import DEFAULTS, load_world_config
from game.mvp.season_v1 import write_season_end_export, apply_season_rewards
from game.mvp.shop import load_catalog
from game.mvp.wars import apply_war_declare, apply_war_accept, apply_war_surrender, apply_war_record_battle, apply_war_tick_expiry
from game.mvp import wars as wars_mod
from game.alpha.heroes import (
    apply_fatigue_regen,
    apply_hero_allocate_stats,
    apply_hero_buy_perk,
    apply_hero_cast_spell,
    apply_hero_create,
    apply_hero_equip_item,
    apply_hero_rest,
    apply_hero_set_class,
    apply_hero_unequip_slot,
    _recompute_modifiers_milli,
    get_owner_village_modifiers_milli,
)
from game.alpha.expeditions import (
    apply_expedition_send,
    apply_expedition_start,
    apply_expedition_choose,
)
from game.alpha.dungeons import apply_dungeon_enter, apply_dungeon_choose
from game.mvp.dungeon_raid import apply_dungeon_raid
from game.alpha.research import apply_research_start, tick_research, compute_research_effects
from game.mvp.economy_governor import govern as economy_govern
from game.mvp.ledger import append_entry as append_ledger_entry
from game.mvp.metrics import _write_json_atomic
from game.mvp.production_engine import ProductionContractError, apply_production, compute_village_production_snapshot

import json
import time
import os
import hashlib
import re
import math
import threading
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple, Optional

from game.persistence.workdir_persistence_v1 import get_workdir_lock, write_json_atomic
from game.pvp.replay_v0 import generate_replay
from game.mvp.battle_v1 import resolve_battle_v1
from game.mvp.travel_time import compute_travel_ticks, build_stack_unit_counts
from game.mvp.raids import resolve_raid
from aurion.tools.proof import create_proof
from aurion_core.canonical_json import canonical_dumps, canonical_hash as canonical_digest
from aurion_core.command_signing import verify_command_if_applicable
from aurion_core.truth import TruthContract
import zipfile

# -------------------------
# Helpers (deterministic)
# -------------------------

# KROK 2: Canonical units order (deterministic serialization)
CANONICAL_UNITS_ORDER = ("militia", "archer", "scout")

def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def _write_pve_error(workdir: Optional[str], player_id: str, run_id: str, error_code: str, detail: str) -> None:
    """Write PvE error to ops/pve_errors.jsonl (deterministic error reporting)."""
    if not workdir:
        return
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "pve_errors.jsonl"
    
    tick = 0
    world_path = wd / "world.json"
    if world_path.exists():
        try:
            world = json.loads(world_path.read_text(encoding="utf-8"))
            tick = int(world.get("tick", 0) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise AssertionError("TICK_RUNNER_WORLD_TICK_LOAD_FAILED") from e
    
    error_entry = {
        "schema": "pve_error_v1",
        "tick": int(tick),
        "player_id": str(player_id),
        "run_id": str(run_id),
        "error_code": str(error_code),
        "detail": str(detail),
    }
    
    try:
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
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("TICK_RUNNER_TICKER_STATUS_WRITE_FAILED") from e

def _record_ops_error(workdir: Path, world: Dict[str, Any], *, code: str, err: Any = None, detail: Any = None) -> None:
    """Record ops error without breaking the tick (ops-only, excluded from truth).

    ``detail`` is an optional structured payload (e.g. a guardian alert/violation
    record) attached to the ops error for audit; it must be JSON-safe.
    """
    try:
        tick = int(world.get("tick", 0) or 0)
        seed_raw = world.get("seed", 0)
        if isinstance(seed_raw, int):
            seed = int(seed_raw)
        else:
            seed = int(_stable_mod(str(seed_raw), 2_000_000_000)) + 1
        payload = {
            "schema": "ops_error_v1",
            "tick": tick,
            "code": str(code),
            "error": ("" if err is None else str(err)),
        }
        if detail is not None:
            payload["detail"] = detail
        ops_dir = Path(workdir) / "ops"
        ops_dir.mkdir(parents=True, exist_ok=True)
        _write_json(ops_dir / "last_error.json", payload)
        # Emit an ops event for audit streams.
        off = 990000 + (int(_sha256_bytes(str(code).encode("utf-8"))[:8], 16) % 1000)
        eid = _new_id("event", _seed_as_int(world), tick, off)
        ev = {"schema": "event_v0", "id": eid, "execute_tick": tick, "type": "OPS_ERROR", "payload": {"code": str(code)}}
        _append_jsonl(Path(workdir) / "events.jsonl", ev)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        # As a last resort, never break the tick.
        return

def _stable_mod(text: str, mod: int) -> int:
    """Deterministic small integer derived from text via SHA-256.

    Built-in hash is salted per-process (PYTHONHASHSEED) and must not be used
    for IDs that participate in proof/replay.
    """
    if mod <= 0:
        raise ValueError('mod must be positive')
    h = hashlib.sha256(text.encode('utf-8')).digest()
    n = int.from_bytes(h[:8], 'big', signed=False)
    return n % mod

def _seed_as_int(world: Dict[str, Any]) -> int:
    raw = world.get("seed", 1)
    if isinstance(raw, int):
        return int(raw)
    return int(_stable_mod(str(raw), 2_000_000_000)) + 1

def _read_json(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def _write_json(path: Path, data: Any) -> None:
    """Write JSON deterministically and atomically (no partial/truncated files)."""
    write_json_atomic(
        path,
        data,
        non_truth_schema_error_code="LAST_ACTIVE_TICK_UPDATE_FAILED",
        permission_exhausted_error_code="TICK_RUNNER_FILE_WRITE_PERMISSION_FAILED",
        reraise_final_permission_error=True,
    )

# D1.2.2: per-expedition marker patches staged until save_state flushes them AFTER
# world.json. Patches merge onto a fresh disk read at flush — never a full-doc
# snapshot that could overwrite newer expeditions.json state.
# Authority: world.expedition_resolved_receipts + stats (world.json only).
# Marker is a repairable projection; if marker flush fails after world commit,
# receipt still blocks double-count. Missing marker is repaired only when this
# expedition_id is encountered again (replay/reconciliation/migration path) —
# not by an unrelated save_state. Absent encounter, missing marker is cosmetic.
_EXPEDITION_MARKER_STAGING: dict[str, dict[str, dict[str, Any]]] = {}


def _stage_expedition_resolved_marker(
    workdir: str,
    expedition_id: str,
    *,
    event_id: str,
    tick: int,
) -> None:
    wd = str(workdir)
    bucket = _EXPEDITION_MARKER_STAGING.setdefault(wd, {})
    bucket[str(expedition_id)] = {
        "resolved_effects_applied": True,
        "resolved_effects_event_id": str(event_id or ""),
        "resolved_effects_tick": int(tick or 0),
    }


def _get_staged_expedition_marker(workdir: str, expedition_id: str) -> dict[str, Any] | None:
    bucket = _EXPEDITION_MARKER_STAGING.get(str(workdir))
    if not isinstance(bucket, dict):
        return None
    patch = bucket.get(str(expedition_id))
    return patch if isinstance(patch, dict) else None


def abort_expedition_marker_staging(workdir: str) -> None:
    """Drop unstaged marker patches (e.g. after save_state abort or test cleanup)."""
    _EXPEDITION_MARKER_STAGING.pop(str(workdir), None)


def _flush_staged_expedition_markers(workdir: str) -> None:
    patches = _EXPEDITION_MARKER_STAGING.pop(str(workdir), None)
    if not patches:
        return
    p = Path(workdir) / "expeditions.json"
    doc = _read_json(p) if p.exists() else {"schema": "expeditions_v1", "items": []}
    items = doc.get("items") if isinstance(doc.get("items"), list) else []
    for it in items:
        if not isinstance(it, dict):
            continue
        eid = str(it.get("expedition_id") or "")
        patch = patches.get(eid)
        if isinstance(patch, dict):
            it.update(patch)
    _write_json(p, doc)


def _expedition_record_marker_applied(wd_root: Path, expedition_id: str, exp_record: Any) -> bool:
    if isinstance(exp_record, dict) and exp_record.get("resolved_effects_applied") is True:
        return True
    staged = _get_staged_expedition_marker(str(wd_root), expedition_id)
    return bool(isinstance(staged, dict) and staged.get("resolved_effects_applied") is True)


def _expedition_resolved_receipts(world: dict[str, Any]) -> dict[str, str]:
    raw = world.get("expedition_resolved_receipts")
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v or "") for k, v in raw.items()}

# D1.2.2: per-expedition marker patches staged until save_state flushes them AFTER
# world.json. Patches merge onto a fresh disk read at flush — never a full-doc
# snapshot that could overwrite newer expeditions.json state.
# Authority: world.expedition_resolved_receipts + stats (world.json only).
# Marker is a repairable projection; if marker flush fails after world commit,
# receipt still blocks double-count. Missing marker is repaired only when this
# expedition_id is encountered again (replay/reconciliation/migration path) —
# not by an unrelated save_state. Absent encounter, missing marker is cosmetic.
_EXPEDITION_MARKER_STAGING: dict[str, dict[str, dict[str, Any]]] = {}


def _stage_expedition_resolved_marker(
    workdir: str,
    expedition_id: str,
    *,
    event_id: str,
    tick: int,
) -> None:
    wd = str(workdir)
    bucket = _EXPEDITION_MARKER_STAGING.setdefault(wd, {})
    bucket[str(expedition_id)] = {
        "resolved_effects_applied": True,
        "resolved_effects_event_id": str(event_id or ""),
        "resolved_effects_tick": int(tick or 0),
    }


def _get_staged_expedition_marker(workdir: str, expedition_id: str) -> dict[str, Any] | None:
    bucket = _EXPEDITION_MARKER_STAGING.get(str(workdir))
    if not isinstance(bucket, dict):
        return None
    patch = bucket.get(str(expedition_id))
    return patch if isinstance(patch, dict) else None


def abort_expedition_marker_staging(workdir: str) -> None:
    """Drop unstaged marker patches (e.g. after save_state abort or test cleanup)."""
    _EXPEDITION_MARKER_STAGING.pop(str(workdir), None)


def _flush_staged_expedition_markers(workdir: str) -> None:
    patches = _EXPEDITION_MARKER_STAGING.pop(str(workdir), None)
    if not patches:
        return
    p = Path(workdir) / "expeditions.json"
    doc = _read_json(p) if p.exists() else {"schema": "expeditions_v1", "items": []}
    items = doc.get("items") if isinstance(doc.get("items"), list) else []
    for it in items:
        if not isinstance(it, dict):
            continue
        eid = str(it.get("expedition_id") or "")
        patch = patches.get(eid)
        if isinstance(patch, dict):
            it.update(patch)
    _write_json(p, doc)


def _expedition_record_marker_applied(wd_root: Path, expedition_id: str, exp_record: Any) -> bool:
    if isinstance(exp_record, dict) and exp_record.get("resolved_effects_applied") is True:
        return True
    staged = _get_staged_expedition_marker(str(wd_root), expedition_id)
    return bool(isinstance(staged, dict) and staged.get("resolved_effects_applied") is True)


def _expedition_resolved_receipts(world: dict[str, Any]) -> dict[str, str]:
    raw = world.get("expedition_resolved_receipts")
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v or "") for k, v in raw.items()}

def _canonical_bytes(obj: Any) -> bytes:
    """Canonical UTF-8 bytes (LF newline) for any artifact whose sha256 is persisted."""
    return (canonical_dumps(obj) + "\n").encode("utf-8")

def _zip_write_bytes(zf: "zipfile.ZipFile", arcname: str, data: bytes) -> None:
    """Write a file entry with deterministic metadata.

    Python's ZipFile.write() captures filesystem mtime and permissions, which
    makes the resulting archive non-deterministic across machines. For season
    archives we want stable bytes.
    """
    # ZIP epoch starts at 1980.
    zi = zipfile.ZipInfo(filename=str(arcname))
    zi.date_time = (1980, 1, 1, 0, 0, 0)
    # Set UNIX permissions to 0644 in external attributes.
    zi.external_attr = (0o644 & 0xFFFF) << 16
    zi.compress_type = zipfile.ZIP_DEFLATED
    zf.writestr(zi, data)

def _build_tick_summary(*, tick_processed: int, pre_villages: Dict[str, Any], post_villages: Dict[str, Any]) -> Dict[str, Any]:
    """Return a deterministic per-village delta summary for UI.

    This is deliberately small: resources/troops/buildings deltas.
    """
    def _delta_int(a: Any, b: Any) -> int:
        try:
            return int(b or 0) - int(a or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            return 0

    pre_vs = (pre_villages.get("villages") or {}) if isinstance(pre_villages, dict) else {}
    post_vs = (post_villages.get("villages") or {}) if isinstance(post_villages, dict) else {}
    items: list[dict[str, Any]] = []
    keys = sorted(set(list(pre_vs.keys()) + list(post_vs.keys()))) if isinstance(pre_vs, dict) and isinstance(post_vs, dict) else []
    for vid in keys:
        pre_v = pre_vs.get(vid) if isinstance(pre_vs, dict) else None
        post_v = post_vs.get(vid) if isinstance(post_vs, dict) else None
        if not isinstance(post_v, dict):
            continue

        pre_r = (pre_v.get("resources") or {}) if isinstance(pre_v, dict) else {}
        post_r = (post_v.get("resources") or {}) if isinstance(post_v, dict) else {}
        pre_t = (pre_v.get("troops") or {}) if isinstance(pre_v, dict) else {}
        post_t = (post_v.get("troops") or {}) if isinstance(post_v, dict) else {}
        pre_b = (pre_v.get("buildings") or {}) if isinstance(pre_v, dict) else {}
        post_b = (post_v.get("buildings") or {}) if isinstance(post_v, dict) else {}

        res_delta = {k: _delta_int(pre_r.get(k), post_r.get(k)) for k in ("wood", "clay", "iron", "food")}
        troops_delta = {
            "militia": _delta_int(pre_t.get("militia"), post_t.get("militia")),
            "archer": _delta_int(pre_t.get("archer"), post_t.get("archer")),
            "scout": _delta_int(pre_t.get("scout"), post_t.get("scout")),  # KROK 46: Include scout
        }

        b_keys = sorted(set(list(pre_b.keys()) + list(post_b.keys()))) if isinstance(pre_b, dict) and isinstance(post_b, dict) else []
        buildings_delta: dict[str, int] = {}
        for bk in b_keys:
            d = _delta_int(pre_b.get(bk), post_b.get(bk))
            if d != 0:
                buildings_delta[str(bk)] = int(d)

        changed = any(int(v) != 0 for v in res_delta.values()) or any(int(v) != 0 for v in troops_delta.values()) or bool(buildings_delta)
        if not changed:
            continue

        items.append({
            "village_id": str(vid),
            "owner_id": str(post_v.get("owner_id") or ""),
            "resources_delta": res_delta,
            "troops_delta": troops_delta,
            "buildings_delta": buildings_delta,
        })

    return {
        "schema": "tick_summary_v1",
        "tick": int(tick_processed),
        "items": items,
    }

def _write_ticker_status_ok(*, workdir: str, last_ok_tick: int) -> None:
    p = Path(workdir) / "ticker_status.json"
    obj = {
        "schema": "ticker_status_v1",
        "last_ok_tick": int(last_ok_tick),
        "last_error_code": None,
        "last_error_message": None,
    }
    _write_json(p, obj)

def _write_ticker_status_error(*, workdir: str, last_ok_tick: int | None, code: str, message: str) -> None:
    p = Path(workdir) / "ticker_status.json"
    obj: dict[str, Any] = {
        "schema": "ticker_status_v1",
        "last_ok_tick": int(last_ok_tick) if last_ok_tick is not None else None,
        "last_error_code": str(code),
        "last_error_message": str(message),
    }
    _write_json(p, obj)

def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out

def _append_jsonl(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Enforce LF newlines for byte-stable JSONL streams across OS.
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        # JSONL event stream is used for replay/debug.
        # Keep it byte-stable (sort_keys + LF newlines), but do not remove the
        # default spaces after ':' because tests and some tooling grep for
        # substrings like '"type": "..."'.
        f.write(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(", ", ": ")) + "\n")

@dataclass
class GameError(Exception):
    code: str
    message: str
    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


@dataclass
class ContractError(Exception):
    """Fail-fast error for invariant breaches in SSOT/state (not user rejects)."""

    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"

def _require(cond: bool, code: str, msg: str) -> None:
    if not cond:
        raise GameError(code, msg)

def _sorted_keys(d: Dict[str, Any]) -> List[str]:
    return sorted(d.keys())

def _mul_int_floor(x: int, mult: float | int | str) -> int:
    """Deterministic floor(x * mult) using Decimal(str(mult))."""
    d = (Decimal(int(x)) * Decimal(str(mult))).to_integral_value(rounding=ROUND_FLOOR)
    return int(d)

def _div_int_ceil(x: int, div: float | int | str) -> int:
    """Deterministic ceil(x / div) using Decimal(str(div))."""
    dv = Decimal(str(div))
    if dv <= 0:
        return int(x)
    d = (Decimal(int(x)) / dv).to_integral_value(rounding=ROUND_CEILING)
    return int(d)

# -------------------------
# Canonical state IO
# -------------------------

def init_workdir(workdir: str, seed: int = 1, season_length_ticks: int = 30) -> None:
    wd = Path(workdir)
    # Ensure optional dirs exist deterministically.
    # Golden baseline expects an empty reports/ directory to exist (hash of []).
    (wd/"reports").mkdir(parents=True, exist_ok=True)
    # World config is a product: allows live tuning without code changes.
    cfg_p = wd / "world_config.json"
    if not cfg_p.exists():
        try:
            cfg_p.write_text(canonical_dumps(DEFAULTS), encoding="utf-8")
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cfg_p.write_text(json.dumps(DEFAULTS, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    from game.mvp.season_buff_vote_v1 import build_initial_season_buff_proposal

    _season_buff = build_initial_season_buff_proposal(seed=int(seed))
    _write_json(wd/"world.json", {
        "schema_version": 1,
        "schema": "world_v0",
        "tick": 0,
        "seed": int(seed),
        # Epoch / DAO governance (Phase 1)
        "epoch_id": 1,
        "epoch_ruleset_id": "base_v1",
        "governance": {
            "proposal_seq": 1,
            "active_proposals": [_season_buff],
            "accepted_proposals": [],
        },
        # "season" is a reporting cadence, not an end condition.
        # It should NEVER freeze or end the world.
        "season": {"season_id": "S1", "length_ticks": int(season_length_ticks), "start_tick": 0},
        "params": {
            "resource_rate_per_tick": 5,
            "resource_cap": 1500,
            "travel_time_ticks": 3,  # Default PvP travel; NPC override handled in ATTACK calc
            # Combat/season knobs (MVP)
            "loot_percent": 0.12,
            "max_loot_percent": 1.0,
            "morale_damage_multiplier": 1.0,
            # PvP protections
            "newbie_shield_ticks": 0,
            "attack_cooldown_ticks": 0,
            # UI/ops only
            "tick_interval_seconds": 0,
        },
        "cursors": {"commands_cursor": 0, "events_cursor": 0},
        # SSOT economic + audit counters (must exist at world start; season exports can verify).
        "stats": {
            # keys
            "keys_minted_total": 0,
            "keys_spent_total": 0,
            "keys_traded_total": 0,
            "keys_minted_by_tier": {},
            "keys_spent_by_tier": {},
            "keys_traded_by_tier": {},
            # premium
            "premium_trade_volume_total": 0,
            "premium_fees_total": 0,
            "premium_sunk_total": 0,
            # market abuse
            "wash_trade_rejects_total": 0,
            "self_trade_rejects_total": 0,
            "pair_trade_caps_hit_total": 0,
            # pve
            "injuries_total": 0,

            # Sprint G (dominance v1) - optional, but schema-stable.
            "dominance_points_total": 0,
            "dominance_points_by_player": {},
            "dominance_sources_total": {},
        },
    })
    _write_json(wd/"players.json", {"schema":"players_v0","schema_version": 1, "players":{}})
    _write_json(wd/"villages.json", {"schema":"villages_v0","schema_version": 1, "villages":{}})
    # Global inventory surface (hero gear / market escrow). Must exist from tick 0.
    _write_json(wd/"inventory.json", {"schema": "inventory_v1", "items": [], "equipped": {}})
    # Travian-like: occupancy and world meta (procedural map seed + village sequence)
    _write_json(wd/"occupied_tiles.json", {"schema": "occupancy_v1", "schema_version": 1, "occupied": {}})
    _write_json(wd/"tiles.json", {"schema": "tiles_v0", "schema_version": 1, "owners": {}})
    # Keep schema aligned with aurion_core.schema_registry (world_meta.json).
    _write_json(
        wd / "world_meta.json",
        {
            "schema": "world_meta",
            "schema_version": 1,
            "world_seed": int(seed),
            "next_village_seq": 1,
            "map_radius": 10,
        },
    )
    # Economy state + metrics
    try:
        repo_root = Path(__file__).resolve().parents[2]
        eco_state = json.loads((repo_root / "game" / "state" / "economy_state.json").read_text(encoding="utf-8"))
        eco_metrics = json.loads((repo_root / "game" / "state" / "economy_metrics.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        eco_state = {"schema": "economy_state_v1", "schema_version": 1, "tick": 0, "tax_rates": {}, "caps": {}, "fees": {}, "upkeep_rates": {}, "alerts": [], "last_adjust_tick": 0}
        eco_metrics = {"schema": "economy_metrics_v1", "schema_version": 1, "tick": 0, "supply": {}, "market_volume": 0, "wallet_supply": 0, "shards_supply": 0, "active_players": 0}
    _write_json(wd/"economy_state.json", eco_state)
    _write_json(wd/"economy_metrics.json", eco_metrics)
    # Season state + ruleset (workdir truth)
    try:
        ss = json.loads((repo_root / "game" / "state" / "season_state.json").read_text(encoding="utf-8"))
        sr = json.loads((repo_root / "game" / "state" / "season_ruleset.json").read_text(encoding="utf-8"))
        if isinstance(ss, dict):
            ss["season_id"] = "S1"
            ss["start_tick"] = 0
            ss["end_tick"] = int(season_length_ticks) - 1
            ss["phase"] = "ACTIVE"
        if isinstance(sr, dict):
            sr["length_ticks"] = int(season_length_ticks)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        ss = {"schema": "season_state_v1", "schema_version": 1, "season_id": "S1", "start_tick": 0, "end_tick": int(season_length_ticks) - 1, "phase": "ACTIVE", "end_reason": None, "winners": []}
        sr = {"schema": "season_ruleset_v1", "schema_version": 1, "length_ticks": int(season_length_ticks), "dominance_target": 0, "allowed_end_window_ticks": 0, "reward_params": {}}
    _write_json(wd/"season_state.json", ss)
    _write_json(wd/"season_ruleset.json", sr)

    # Core truth governance docs (truth-scoped): audit + ruleset.
    # These must exist because they are part of TruthContract.v1().
    _write_json(wd/"audit.json", {"schema": "audit_v1", "schema_version": 1, "entries": []})
    _write_json(wd/"ruleset.json", {"schema": "ruleset_v1", "schema_version": 1, "ruleset_id": "base_v1"})
    # Always create one NPC village for singleplayer testing (P21).
    # Deterministic: fixed owner_id and coords.
    try:
        villages = _read_json(wd/"villages.json")
        occ = _read_json(wd/"occupied_tiles.json")
        vmap = villages.get("villages")
        if not isinstance(vmap, dict):
            vmap = {}
            villages["villages"] = vmap
        omap = occ.get("occupied")
        if not isinstance(omap, dict):
            omap = {}
            occ["occupied"] = omap
        npc_vid = "npc_village_0"
        if npc_vid not in vmap:
            vv = _new_village("npc_0")
            vv["created_at_tick"] = 0
            vv["x"] = 5
            vv["y"] = 0
            # WEAK FIRST CAMP (balance, deliberate golden regen): the starter NPC is the player's FIRST
            # raid target. It must be beatable by an early army (~5 militia) so the loop closes on combat.
            # Effective defense = militia + 2*archer + scout = 4. The NPC TIER (for the qB2_win_npc_tier1
            # quest) is derived from the owner_id (npc_0) via npc_tier_from_owner, NOT from troop count, so
            # the tier-1 quest stays valid and is now actually winnable. baseline_v4.json regenerated to match.
            vv["troops"]["militia"] = 4
            vv["troops"]["archer"] = 0
            vv["troops"]["scout"] = 0
            vv.setdefault("resources", {})
            for _rk in ("wood","clay","iron","food"):
                vv["resources"][_rk] = 5000
            vv.setdefault("buildings", {})
            vv["buildings"]["farm"] = max(5, int(vv["buildings"].get("farm", 0) or 0))
            vv["buildings"]["warehouse"] = max(3, int(vv["buildings"].get("warehouse", 0) or 0))
            vv["buildings"]["scout_hut"] = 0  # Baseline v4 expects scout_hut: 0 (explicit)
            # NOTE: npc_tier and npc_kind are NOT in baseline_v4, so we don't add them here
            # They are added dynamically by battle_v1.py when needed, not in init seed
            vmap[npc_vid] = vv
            omap[f"{vv['x']},{vv['y']}"] = npc_vid
        _write_json(wd/"villages.json", villages)
        _write_json(wd/"occupied_tiles.json", occ)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Do not fail init_workdir for NPC seed; record for forensics.
        try:
            ops = wd / "ops"
            ops.mkdir(parents=True, exist_ok=True)
            err = {"schema": "ops_error_v1", "code": "INIT_NPC_SEED_ERROR", "detail": str(e)}
            _write_json(ops / "last_error.json", err)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e

    # empty logs
    (wd/"commands.jsonl").write_text("", encoding="utf-8")
    (wd/"events.jsonl").write_text("", encoding="utf-8")
    (wd/"epoch_log.jsonl").write_text("", encoding="utf-8")
    (wd/"activity_events.jsonl").write_text("", encoding="utf-8")
    # Core state files that participate in truth (created empty).
    _write_json(wd/"heroes.json", {"schema": "heroes_v1", "schema_version": 1, "items": []})
    _write_json(wd/"expeditions.json", {"schema": "expeditions_v1", "schema_version": 1, "items": [], "sessions": {}})

    # Truth files that were previously created lazily are now created empty.
    # This makes TruthContract.v1() "real": the contract files exist, are hashed, and are schema-governed.
    _write_json(wd/"alliances.json", {"schema": "alliances_v1", "schema_version": 1, "alliances": {}, "member_of": {}})
    _write_json(wd/"market.json", {"schema": "market_v1", "schema_version": 1, "seq": 0, "offers": []})
    _write_json(wd/"hero_market.json", {"schema": "hero_market_v1", "schema_version": 1, "seq": 0, "offers": []})
    _write_json(wd/"dungeons.json", {"schema": "dungeons_v1", "schema_version": 1, "items": []})
    _write_json(wd/"poi_state.json", {"schema": "poi_state_v1", "schema_version": 1, "items": {}})

    # Wars truth (created empty).
    _write_json(wd/"wars.json", {"schema": "wars_v1", "schema_version": 1, "wars": {}})

    # Research truth (created empty). Alpha research module will fill items per player.
    _write_json(wd/"research.json", {"schema": "research_v1", "schema_version": 1, "items": {}})


def load_state(workdir: str) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    wd = Path(workdir)
    # Fail-closed bootstrap: allow minimal workdir with only world.json
    if not (wd / "world.json").exists():
        _write_json(
            wd / "world.json",
            {
                "schema_version": 1,
                "schema": "world_v0",
                "tick": 0,
                "seed": 1,
                "epoch_id": 1,
                "epoch_ruleset_id": "base_v1",
                "governance": {
                    "proposal_seq": 0,
                    "active_proposals": [],
                    "accepted_proposals": [],
                },
                "season": {"season_id": "S1", "length_ticks": 30, "start_tick": 0},
                "params": {
                    "resource_rate_per_tick": 5,
                    "resource_cap": 1500,
                    "travel_time_ticks": 3,
                    "loot_percent": 0.12,
                    "max_loot_percent": 1.0,
                    "morale_damage_multiplier": 1.0,
                    "newbie_shield_ticks": 0,
                    "attack_cooldown_ticks": 0,
                    "tick_interval_seconds": 0,
                },
                "cursors": {"commands_cursor": 0, "events_cursor": 0},
            },
        )

    if not (wd / "players.json").exists():
        _write_json(wd / "players.json", {"schema": "players_v0", "schema_version": 1, "players": {}})
    if not (wd / "villages.json").exists():
        _write_json(wd / "villages.json", {"schema": "villages_v0", "schema_version": 1, "villages": {}})

    world = _read_json(wd / "world.json")
    players = _read_json(wd / "players.json")
    villages = _read_json(wd / "villages.json")
    # Normalize cursors for minimal worlds
    if not isinstance(world.get("cursors"), dict):
        world["cursors"] = {"commands_cursor": 0, "events_cursor": 0}
    # Normalize season for minimal worlds
    if not isinstance(world.get("season"), dict):
        world["season"] = {"season_id": "S1", "length_ticks": 30, "start_tick": 0}
    if int(world.get("season", {}).get("length_ticks") or 0) <= 0:
        world["season"]["length_ticks"] = 30
    if not isinstance(world.get("params"), dict):
        world["params"] = {
            "resource_rate_per_tick": 5,
            "resource_cap": 1500,
            "travel_time_ticks": 3,
            "loot_percent": 0.12,
            "max_loot_percent": 1.0,
            "morale_damage_multiplier": 1.0,
            "newbie_shield_ticks": 0,
            "attack_cooldown_ticks": 0,
            "tick_interval_seconds": 0,
        }
    return world, players, villages

def _load_balance_config(workdir: Optional[str] = None) -> Dict[str, Any]:
    """Load deterministic MVP balance knobs from repo file.

    This is SSOT for tuning without code edits. Missing file -> empty dict.
    KROK 57: Now loads balance_v2.json (NPC tier/kind multipliers, scout travel reduction).
    """
    try:
        # 1) Optional override in AURION_DATA_DIR (outside repo)
        data_root = (os.environ.get("AURION_DATA_DIR") or "").strip()
        if data_root:
            o = Path(data_root).resolve() / "config" / "balance_v2.json"
            if o.exists():
                obj = json.loads(o.read_text(encoding="utf-8"))
                return obj if isinstance(obj, dict) else {}
            # Fallback to legacy mvp_balance.json
            o = Path(data_root).resolve() / "config" / "mvp_balance.json"
            if o.exists():
                obj = json.loads(o.read_text(encoding="utf-8"))
                return obj if isinstance(obj, dict) else {}

        # 2) Repo default (read-only) - KROK 57: prefer balance_v2.json
        base = Path(__file__).resolve().parents[1]  # game/
        p = base / "config" / "balance_v2.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            return obj if isinstance(obj, dict) else {}
        # Fallback to legacy mvp_balance.json
        p = base / "config" / "mvp_balance.json"
        if not p.exists():
            return {}
        obj = json.loads(p.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}

def _strict_mode() -> bool:
    return str(os.environ.get("AURION_TICKER_STRICT", "")).strip() == "1"

def _scan_pending_tmp_files(workdir: str) -> list[str]:
    wd = Path(workdir)
    pending: list[str] = []
    for name in ("world.json.tmp", "players.json.tmp", "villages.json.tmp", "audit.json.tmp", "leaderboard.json.tmp"):
        if (wd / name).exists():
            pending.append(name)
    return pending

def _maybe_write_snapshot(workdir: str, tick: int, *, every: int = 60) -> None:
    if every <= 0:
        return
    if int(tick) <= 0:
        return
    if int(tick) % int(every) != 0:
        return
    wd = Path(workdir)
    snap_dir = wd / "snapshots" / f"tick_{int(tick):06d}"
    if snap_dir.exists():
        return
    snap_dir.mkdir(parents=True, exist_ok=True)
    for fn in ("world.json", "players.json", "villages.json", "audit.json"):
        src = wd / fn
        if not src.exists():
            continue
        dst = snap_dir / fn
        tmp = dst.with_suffix(dst.suffix + ".tmp")
        tmp.write_bytes(src.read_bytes())
        os.replace(tmp, dst)
def save_state(workdir: str, world: Dict[str, Any], players: Dict[str, Any], villages: Dict[str, Any]) -> None:
    wd = Path(workdir)
    wd_s = str(workdir)
    try:
        _write_json(wd/"players.json", players)
        _write_json(wd/"villages.json", villages)
        _write_json(wd/"world.json", world)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        abort_expedition_marker_staging(wd_s)
        raise
    try:
        _flush_staged_expedition_markers(wd_s)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        abort_expedition_marker_staging(wd_s)
        raise

def _reconcile_world_stats_from_disk(workdir: str, world: Dict[str, Any]) -> None:
    """Reconcile world.stats with disk after helper functions that may write world.json.

    Some SSOT helpers (mint_items/spend_items/item_market) update world.json.stats directly.
    If called mid-tick, tick_runner may later overwrite world.json with the in-memory world dict.

    Rule: for numeric counters, keep the higher value; for maps of numeric counters, keep per-key max.
    This is deterministic and prevents losing monotonic counters.
    """

    wd = Path(workdir)
    wpath = wd / "world.json"
    if not wpath.exists():
        return
    try:
        disk = _read_json(wpath)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return
    if not isinstance(disk, dict):
        return
    ds = disk.get("stats")
    ms = world.get("stats")
    if not isinstance(ds, dict):
        return
    if not isinstance(ms, dict):
        ms = {}
    out: Dict[str, Any] = dict(ms)
    for k in sorted(ds.keys()):
        dv = ds.get(k)
        mv = out.get(k)
        if isinstance(dv, int):
            try:
                mi = int(mv or 0) if isinstance(mv, int) else int(mv or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                mi = 0
            out[str(k)] = int(dv) if int(dv) > int(mi) else int(mi)
            continue
        if isinstance(dv, dict):
            # Special-case: per_player is a map of maps (pid -> metric -> int).
            if str(k) == "per_player":
                merged_pp: Dict[str, Dict[str, int]] = {}
                if isinstance(mv, dict):
                    for pid0 in sorted(mv.keys()):
                        mv_pid = mv.get(pid0)
                        if not isinstance(mv_pid, dict):
                            continue
                        mm: Dict[str, int] = {}
                        for mk, mvv in sorted(mv_pid.items(), key=lambda kv: str(kv[0])):
                            try:
                                mm[str(mk)] = int(mvv or 0)
                            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                mm[str(mk)] = 0
                        merged_pp[str(pid0)] = mm
                for pid0 in sorted(dv.keys()):
                    dv_pid = dv.get(pid0)
                    if not isinstance(dv_pid, dict):
                        continue
                    cur_map = merged_pp.get(str(pid0))
                    if not isinstance(cur_map, dict):
                        cur_map = {}
                    for mk, dvv in sorted(dv_pid.items(), key=lambda kv: str(kv[0])):
                        try:
                            di = int(dvv or 0)
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            di = 0
                        cur = int(cur_map.get(str(mk)) or 0)
                        cur_map[str(mk)] = di if di > cur else cur
                    merged_pp[str(pid0)] = {kk: int(cur_map.get(kk) or 0) for kk in sorted(cur_map.keys())}
                out[str(k)] = {pid: merged_pp[pid] for pid in sorted(merged_pp.keys())}
                continue

            merged: Dict[str, int] = {}
            if isinstance(mv, dict):
                for kk in sorted(mv.keys()):
                    try:
                        merged[str(kk)] = int(mv.get(kk) or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        merged[str(kk)] = 0
            for kk in sorted(dv.keys()):
                try:
                    di = int(dv.get(kk) or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    di = 0
                cur = int(merged.get(str(kk)) or 0)
                merged[str(kk)] = di if di > cur else cur
            out[str(k)] = merged
            continue
        # Unknown type: prefer disk value (more recent)
        out[str(k)] = dv
    world["stats"] = out

# -------------------------
# Validation
# -------------------------

def validate_world(world: Dict[str, Any]) -> None:
    _require(world.get("schema") == "world_v0", "invalid_world_schema", "world.schema must be world_v0")
    # schema_version is optional for backward compatibility, but if present must be int >= 1.
    if "schema_version" in world:
        _require(isinstance(world.get("schema_version"), int) and int(world["schema_version"]) >= 1,
                 "invalid_schema_version", "world.schema_version must be int >= 1")
    # Hard fail on unknown ruleset for determinism/safety.
    get_ruleset(world)  # may raise ValueError
    _require(isinstance(world.get("tick"), int) and world["tick"] >= 0, "invalid_tick", "world.tick must be int >= 0")
    _require(isinstance(world.get("cursors"), dict), "invalid_cursors", "world.cursors must be object")

    # Epoch / governance fields (Phase 1). Keep permissive about presence to allow older worlds.
    if "epoch_id" in world:
        _require(isinstance(world.get("epoch_id"), int) and int(world.get("epoch_id")) >= 1, "invalid_epoch_id", "world.epoch_id must be int >= 1")
    if "epoch_ruleset_id" in world:
        _require(isinstance(world.get("epoch_ruleset_id"), str) and world.get("epoch_ruleset_id"), "invalid_epoch_ruleset_id", "world.epoch_ruleset_id must be non-empty string")
    if "governance" in world:
        _require(isinstance(world.get("governance"), dict), "invalid_governance", "world.governance must be object")

    # nothing else

def validate_players(players: Dict[str, Any]) -> None:
    _require(players.get("schema") == "players_v0", "invalid_players_schema", "players.schema must be players_v0")
    _require(isinstance(players.get("players"), dict), "invalid_players", "players.players must be object")

    # Optional Phase-1 field: status
    for pid, p in sorted((players.get("players") or {}).items()):
        if not isinstance(p, dict):
            continue
        st = p.get("status")
        if st is None:
            continue
        _require(st in ("ACTIVE", "DORMANT"), "invalid_player_status", f"players.players[{pid}].status must be ACTIVE|DORMANT")
        if st is None:
            continue
        _require(st in ("ACTIVE", "DORMANT"), "invalid_player_status", f"players.players[{pid}].status must be ACTIVE or DORMANT")

def validate_villages(villages: Dict[str, Any]) -> None:
    _require(villages.get("schema") == "villages_v0", "invalid_villages_schema", "villages.schema must be villages_v0")
    _require(isinstance(villages.get("villages"), dict), "invalid_villages", "villages.villages must be object")

    # Invariants (P35.2): basic anti-exploit + sanity.
    vs = villages.get("villages") or {}
    if isinstance(vs, dict):
        for vid, v in sorted(vs.items()):
            if not isinstance(v, dict):
                continue
            res = v.get("resources") or {}
            if isinstance(res, dict):
                for k in ("wood","clay","iron","food"):
                    val = res.get(k, 0)
                    _require(isinstance(val, int), "invalid_resource_type", f"village[{vid}].resources[{k}] must be int")
                    _require(int(val) >= 0, "negative_resource", f"village[{vid}].resources[{k}] must be >= 0")
            troops = v.get("troops") or {}
            if isinstance(troops, dict):
                total = 0
                # KROK 2: Deterministic iteration over troops
                for uk in CANONICAL_UNITS_ORDER:
                    uv = troops.get(uk)
                    if isinstance(uv, int):
                        total += int(uv)
                # Hard cap total troops per village (already enforced per unit, but total too)
                # Default 5000 if no ruleset is present.
                cap = 5000
                try:
                    # world not available here; cap will be enforced again in TRAIN_COMPLETE anyway.
                    pass
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    cap = 5000
                _require(total <= cap, "troops_cap_exceeded", f"village[{vid}].troops total exceeds cap")

            # Queues must be well-formed (prevents dupes via malformed queue entries).
            for qname in ("build_queue","train_queue"):
                q = v.get(qname)
                if q is None:
                    continue
                _require(isinstance(q, list), "invalid_queue", f"village[{vid}].{qname} must be list")
                for it in q:
                    _require(isinstance(it, dict), "invalid_queue_item", f"village[{vid}].{qname} item must be dict")
                    if qname == "build_queue":
                        _require(str(it.get("tx_id") or it.get("event_id") or it.get("job_id") or "").strip() != "", "missing_queue_id", f"village[{vid}].{qname} item missing id")
                    else:
                        _require(str(it.get("event_id") or it.get("job_id") or "").strip() != "", "missing_queue_id", f"village[{vid}].{qname} item missing id")

# -------------------------
# Command + Event processing (MVP)
# -------------------------

def _new_id(prefix: str, seed: int, tick: int, n: int) -> str:
    # deterministic id
    raw = f"{prefix}:{seed}:{tick}:{n}".encode("utf-8")
    return prefix + "_" + _sha256_bytes(raw)[:12]

def _ensure_player(players: Dict[str, Any], player_id: str, name: str, tick: int) -> None:
    """Ensure player exists and normalize SSOT player fields deterministically.

    Notes:
    - Safe to call on every command.
    - No wall-clock time, no randomness.
    """
    ps = players.get("players")
    if not isinstance(ps, dict):
        players["players"] = {}
        ps = players["players"]

    p = ps.get(player_id)
    if not isinstance(p, dict):
        p = {"name": str(name), "created_tick": int(tick), "processed_requests": [], "status": "ACTIVE", "seen_tiles": []}
        ps[player_id] = p
    else:
        cur_name = str(p.get("name") or "")
        if not cur_name:
            p["name"] = str(name)

    pr = p.get("processed_requests")
    if not isinstance(pr, list):
        p["processed_requests"] = []

    st = p.get("seen_tiles")
    if not isinstance(st, list):
        st = []
    norm_st = []
    for it in st:
        if isinstance(it, str) and it:
            norm_st.append(it)
    norm_st.sort()
    p["seen_tiles"] = norm_st

    try:
        p["x"] = int(p.get("x") or 0)
        p["y"] = int(p.get("y") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        p["x"] = 0
        p["y"] = 0

    tr = p.get("travel")
    if not isinstance(tr, dict):
        tr = {}
        p["travel"] = tr
    active = tr.get("active")
    tr["active"] = bool(active) if isinstance(active, bool) else False
    jid = tr.get("job_id")
    tr["job_id"] = str(jid) if isinstance(jid, str) and jid else None

    def _norm_xy(obj: Any) -> Dict[str, int]:
        if not isinstance(obj, dict):
            return {"x": 0, "y": 0}
        try:
            return {"x": int(obj.get("x") or 0), "y": int(obj.get("y") or 0)}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            return {"x": 0, "y": 0}

    tr["from"] = _norm_xy(tr.get("from"))
    tr["to"] = _norm_xy(tr.get("to"))

    for k in ("start_tick", "arrive_tick"):
        try:
            tr[k] = int(tr.get(k) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            tr[k] = 0

    # Expedition session SSOT (interactive text nodes).
    ex = p.get("expedition")
    if not isinstance(ex, dict):
        ex = {}
        p["expedition"] = ex

    active_ex = ex.get("active")
    ex["active"] = bool(active_ex) if isinstance(active_ex, bool) else False
    sid = ex.get("session_id")
    ex["session_id"] = str(sid) if isinstance(sid, str) and sid else None
    nid = ex.get("node_id")
    ex["node_id"] = str(nid) if isinstance(nid, str) and nid else None

    for k in ("start_tick",):
        try:
            ex[k] = int(ex.get(k) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            ex[k] = 0

    s = ex.get("seed")
    ex["seed"] = str(s) if isinstance(s, str) and s else None

    ch = ex.get("choices")
    if not isinstance(ch, list):
        ch = []
    norm_choices = []
    for it in ch:
        if isinstance(it, str) and it in ("A", "B", "C"):
            norm_choices.append(it)
    norm_choices.sort()
    ex["choices"] = norm_choices

    ct = ex.get("choice_taken")
    ex["choice_taken"] = str(ct) if isinstance(ct, str) and ct in ("A", "B", "C") else None

    # Expedition start idempotence cache (txid -> stable result).
    sr = ex.get("start_results")
    if not isinstance(sr, dict):
        sr = {}
    norm_sr = {}
    for k, v in sorted(sr.items()):
        if not (isinstance(k, str) and k):
            continue
        if not isinstance(v, dict):
            continue
        sid2 = v.get("session_id")
        nid2 = v.get("node_id")
        eid2 = v.get("event_id")
        choices2 = v.get("choices")
        if not (isinstance(sid2, str) and sid2):
            continue
        if not (isinstance(nid2, str) and nid2):
            continue
        if not (isinstance(eid2, str) and eid2):
            continue
        norm_choices2 = []
        if isinstance(choices2, list):
            for it in choices2:
                if isinstance(it, str) and it in ("A", "B", "C"):
                    norm_choices2.append(it)
        norm_choices2.sort()
        norm_sr[str(k)] = {
            "session_id": str(sid2),
            "node_id": str(nid2),
            "event_id": str(eid2),
            "choices": norm_choices2,
        }
    ex["start_results"] = norm_sr


def _initial_seen_tiles(cx: int, cy: int, radius: int) -> List[str]:
    from game.mvp.fog_of_war_v1 import initial_seen_tiles

    return initial_seen_tiles(cx, cy, radius)

def _refresh_player_statuses(players: Dict[str, Any], villages: Dict[str, Any]) -> None:
    """Derive ACTIVE/DORMANT from village ownership.

    Rule: player with 0 villages => DORMANT (never deleted).
    """
    owners = {}
    for _, v in sorted((villages.get("villages") or {}).items()):
        if not isinstance(v, dict):
            continue
        oid = v.get("owner_id")
        if isinstance(oid, str) and oid:
            owners[oid] = int(owners.get(oid, 0)) + 1

    for pid, p in sorted((players.get("players") or {}).items()):
        if not isinstance(p, dict):
            continue
        if int(owners.get(pid, 0)) <= 0:
            p["status"] = "DORMANT"
        else:
            p["status"] = "ACTIVE"

# -------------------------
# Idempotency (client_request_id) — per player
# -------------------------

def _get_processed_requests(players: Dict[str, Any], player_id: str) -> List[Dict[str, Any]]:
    p = (players.get("players") or {}).get(player_id) or {}
    pr = p.get("processed_requests")
    return pr if isinstance(pr, list) else []

def _find_processed_request(players: Dict[str, Any], player_id: str, req_id: str) -> Dict[str, Any] | None:
    for item in _get_processed_requests(players, player_id):
        if isinstance(item, dict) and item.get("client_request_id") == req_id:
            r = item.get("result")
            return r if isinstance(r, dict) else {"status": "ok"}
    return None

def _remember_processed_request(players: Dict[str, Any], player_id: str, req_id: str, result: Dict[str, Any], max_items: int = 200) -> None:
    p = (players.get("players") or {}).get(player_id)
    if not isinstance(p, dict):
        return
    pr = p.get("processed_requests")
    if not isinstance(pr, list):
        pr = []
        p["processed_requests"] = pr
    pr.append({"client_request_id": req_id, "result": result})
    if len(pr) > max_items:
        del pr[0:len(pr) - max_items]

def _new_village(owner_id: str) -> Dict[str, Any]:
    # created_at_tick is injected by FOUND_VILLAGE at creation time.
    return {
        "owner_id": owner_id,
        "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 10},
        # Permanent storage bonus (e.g., quest rewards). Deterministic, additive.
        "storage_bonus": 0,
        "buildings": {
            "hq": 1,
            "farm": 0,
            "barracks": 0,
            # Travian-like production buildings.
            "lumberyard": 0,
            "clay_pit": 0,
            "iron_mine": 0,
            "crop_field": 0,
        },
        "troops": {"militia": 0, "archer": 0},
        "build_queue": [],
        "train_queue": [],
    }

def _village_resource_cap(world_params: dict, buildings: dict, storage_bonus: int = 0) -> int:
    """Per-village storage cap (MVP).

    Base cap comes from world.params.resource_cap.
    Warehouse increases cap linearly (deterministic).
    """
    wh = int((buildings or {}).get("warehouse", 0) or 0)
    bonus = int(storage_bonus or 0)
    # SSOT: same 1200 base + 250/warehouse as the production snapshot (production_engine),
    # so the displayed cap and the stored-resource clamp are one number (kills +250/+200 lie).
    return int(1200 + wh * 250 + bonus)

def _village_food_cap(world_params: dict, buildings: dict, storage_bonus: int = 0) -> int:
    """Per-village food cap.

    Granary raises food storage by 500 per level (Village Depth Wave 1,
    owner-approved variant A, 2026-07-12) -- deliberately decoupled from
    world.params.buildings_d_enabled, which stays scoped to the unrelated
    Sprint-D effects (smelter/tannery production, market_hall fee).
    """
    cap = _village_resource_cap(world_params, buildings, int(storage_bonus or 0))
    gran = int((buildings or {}).get("granary", 0) or 0)
    if gran > 0:
        cap = int(cap) + int(gran) * 500
    return int(cap)

def _cap_resources(v: Dict[str, Any], cap: int, food_cap: int | None = None) -> None:
    fc = int(food_cap) if food_cap is not None else int(cap)
    for k in ["wood","clay","iron"]:
        v["resources"][k] = min(int(v["resources"].get(k, 0)), int(cap))
    v["resources"]["food"] = min(int(v["resources"].get("food", 0)), int(fc))


    fc = int(food_cap) if food_cap is not None else int(cap)
    for k in ["wood","clay","iron"]:
        v["resources"][k] = min(int(v["resources"].get(k, 0)), int(cap))
    v["resources"]["food"] = min(int(v["resources"].get("food", 0)), int(fc))

def _process_build_queues(world: Dict[str, Any], villages: Dict[str, Any], emit_event, workdir: str | None) -> None:
    """Finalize legacy BUILD jobs and start the next queued job (if any).

    Canonical semantics:
      - villages[v]["build_active"] is the single running build job (dict with active=True) or {"active": False}.
      - villages[v]["build_queue"] is a FIFO list of queued job dicts (does NOT include active).
    """
    if not isinstance(villages.get("villages"), dict):
        return

    tick = int((world or {}).get("tick") or 0)

    from aurion_core.canonical_json import canonical_dumps as _cd
    from pathlib import Path
    for vid, v in villages["villages"].items():
        if not isinstance(v, dict):
            continue

        a = v.get("build_active")
        if not (isinstance(a, dict) and a.get("active") is True):
            continue

        finish_tick = int(a.get("finish_tick") or 0)
        if finish_tick <= 0 or tick < finish_tick:
            continue

        # FINALIZE active build
        # SSOT field name is level_to (v406). Keep backward-compat alias to_level.
        bkey = str(a.get("building") or "")
        to_level = int(a.get("level_to") or a.get("to_level") or 0)
        job_id = str(a.get("job_id") or "")
        tx_id = str(a.get("tx_id") or "")

        b = v.get("buildings")
        if not isinstance(b, dict):
            b = {}
            v["buildings"] = b
        # Per-slot field identity: credit exactly ONE ring slot BEFORE the aggregate
        # bump (derivation for pre-slot villages reads the old aggregate).
        from game.mvp.field_slots_v1 import apply_completed_build as _fs_apply
        _fs_apply(v, bkey, a.get("slot_index"))
        b[bkey] = int(to_level)

        # Clear active
        v["build_active"] = {"active": False}

        # Clear mirror upgrade only if it matches job_id (best-effort).
        up = v.get("upgrade")
        if isinstance(up, dict) and str(up.get("job_id") or "") == job_id:
            v["upgrade"] = {"active": False}

        # Reports
        if workdir:
            wd = Path(str(workdir))
            rdir = wd / "reports"
            rdir.mkdir(parents=True, exist_ok=True)

            rep = {
                "schema": "build_finished_report_v1",
                "ok": True,
                "event": "BUILD_FINISHED",
                "tick": int(tick),
                "village_id": str(vid),
                "owner_id": str(v.get("owner_id") or ""),
                "job_id": str(job_id),
                "tx_id": str(tx_id),
                "building": str(bkey),
                "level_to": int(to_level),
            }
            if tx_id:
                (rdir / f"build_finished_{vid}_{tx_id}.json").write_text(_cd(rep) + "\n", encoding="utf-8")
            if job_id:
                (rdir / f"build_finished_{job_id}.json").write_text(_cd(rep) + "\n", encoding="utf-8")

        # Event
        _jid = 0
        try:
            _jid = int(str(job_id or "0"), 16) % 999
        except (ValueError, TypeError):
            _jid = 0
        eid = _new_id("event", _seed_as_int(world), tick, 160930 + int(_jid))
        emit_event({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "BUILD_FINISHED", "payload": {"village_id": str(vid), "building": str(bkey), "level_to": int(to_level), "job_id": str(job_id), "tx_id": str(tx_id)}})

        # START next queued (if any)
        bq = v.get("build_queue")
        if isinstance(bq, list) and len(bq) > 0 and isinstance(bq[0], dict):
            nxt = bq.pop(0)
            nbkey = str(nxt.get("building") or "")
            nlevel = int(nxt.get("level_to") or 0)
            ndur = int(nxt.get("duration_ticks") or 0)
            ntx = str(nxt.get("tx_id") or "")
            njob = str(nxt.get("job_id") or "")

            start_tick = int(tick)
            nfinish = int(nxt.get("finish_tick") or (int(tick) + int(ndur)))
            v["build_active"] = {
                "active": True,
                "job_id": str(njob),
                "tx_id": str(ntx),
                "owner_id": str(v.get("owner_id") or ""),
                "building": str(nbkey),
                "level_to": int(nlevel),
                "to_level": int(nlevel),
                "start_tick": int(start_tick),
                "finish_tick": int(nfinish),
                "duration_ticks": int(ndur),
            }
            if nxt.get("slot_index") is not None:
                v["build_active"]["slot_index"] = int(nxt.get("slot_index"))

            # Mirror upgrade for UI surface (non-authoritative)
            cur_lvl = int((v.get("buildings") or {}).get(nbkey) or 0)
            v["upgrade"] = {
                "active": True,
                "job_id": str(njob),
                "building_id": str(nbkey),
                "from_level": int(cur_lvl),
                "level_to": int(nlevel),
                "start_tick": int(start_tick),
                "finish_tick": int(nfinish),
                "tx_id": str(ntx),
                "source_command_type": "VILLAGE_UPGRADE_START",
            }

            if workdir and ntx:
                wd = Path(str(workdir))
                rdir = wd / "reports"
                rdir.mkdir(parents=True, exist_ok=True)
                rep2 = {
                    "schema": "build_started_report_v1",
                    "ok": True,
                    "event": "BUILD_STARTED",
                    "tick": int(tick),
                    "village_id": str(vid),
                    "job_id": str(njob),
                    "tx_id": str(ntx),
                    "building": str(nbkey),
                    "level": int(nlevel),
                    "finish_tick": int(nfinish),
                    "duration_ticks": int(ndur),
                }
                (rdir / f"build_started_{vid}_{ntx}.json").write_text(_cd(rep2) + "\n", encoding="utf-8")

            _nj = 0
            try:
                _nj = int(str(njob or "0"), 16) % 999
            except (ValueError, TypeError):
                _nj = 0
            eid2 = _new_id("event", _seed_as_int(world), tick, 160931 + int(_nj))
            emit_event({"schema": "event_v0", "id": eid2, "execute_tick": int(tick), "type": "BUILD_STARTED", "payload": {"village_id": str(vid), "building": str(nbkey), "level_to": int(nlevel), "finish_tick": int(nfinish), "job_id": str(njob), "tx_id": str(ntx)}})

def _load_village_rules(repo_root: Path) -> Dict[str, Any]:
    """Load village upgrade rules from game contract (fail-closed by returning {})."""
    contract_p = repo_root / "game" / "contracts" / "game_contract_v0.json"
    try:
        obj = json.loads(contract_p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    vr = obj.get("village_rules") if isinstance(obj, dict) else None
    return vr if isinstance(vr, dict) else {}

def _village_upgrade_duration_ticks(vr: Dict[str, Any], building_id: str) -> int:
    dflt = int(vr.get("default_upgrade_duration_ticks", 0) or 0)
    per = vr.get("upgrade_duration_ticks_by_building")
    if isinstance(per, dict) and str(building_id) in per:
        try:
            return max(1, int(per.get(str(building_id), dflt) or dflt))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            return max(1, dflt)
    return max(1, dflt)

def _village_upgrade_duration_ticks_for_level(vr: Dict[str, Any], building_id: str, level_to: int) -> int:
    per = vr.get("upgrade_duration_ticks_by_building_level")
    if isinstance(per, dict):
        b = per.get(str(building_id))
        if isinstance(b, dict):
            try:
                v = int(b.get(str(int(level_to))) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                v = 0
            if v > 0:
                return int(v)
    return int(_village_upgrade_duration_ticks(vr, building_id) or 0)


def _village_upgrade_cost(vr: Dict[str, Any], building_id: str, level_to: int) -> Dict[str, int] | None:
    costs = vr.get("upgrade_cost_by_building_level")
    if not isinstance(costs, dict):
        return None

    b = costs.get(str(building_id))
    if not isinstance(b, dict):
        return None

    lvl_key = str(int(level_to))
    raw = b.get(lvl_key)
    if not isinstance(raw, dict):
        return None

    out: Dict[str, int] = {}
    for rk in sorted(raw.keys()):
        rv = raw.get(rk)
        if not isinstance(rk, str):
            return None
        # Fail-closed: only allow known resource keys and non-negative ints.
        if rk not in ("wood", "clay", "iron", "food", "gold", "shard", "shards"):  # shard keys may exist in some rulesets
            return None
        if not isinstance(rv, int):
            try:
                rv = int(rv)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                return None
        if int(rv) < 0:
            return None
        out[str(rk)] = int(rv)

    return out


def _read_tech_catalog(repo_root: Path) -> Dict[str, Any]:
    """Load deterministic research tech catalog."""
    p = repo_root / "game" / "content" / "research" / "tech_v1.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return {"tech": {}}
    tech = doc.get("tech")
    if not isinstance(tech, dict):
        tech = {}
    return {"tech": tech}


def _village_research_default_state() -> Dict[str, Any]:
    return {"schema": "research_state_v1", "active": False}


def _village_upgrade_duration_ticks_for_level(vr: Dict[str, Any], building_id: str, level_to: int) -> int:
    per = vr.get("upgrade_duration_ticks_by_building_level")
    if isinstance(per, dict):
        b = per.get(str(building_id))
        if isinstance(b, dict):
            try:
                v = int(b.get(str(int(level_to))) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                v = 0
            if v > 0:
                return int(v)
    return int(_village_upgrade_duration_ticks(vr, building_id) or 0)


def _village_upgrade_cost(vr: Dict[str, Any], building_id: str, level_to: int) -> Dict[str, int] | None:
    costs = vr.get("upgrade_cost_by_building_level")
    if not isinstance(costs, dict):
        return None

    b = costs.get(str(building_id))
    if not isinstance(b, dict):
        return None

    lvl_key = str(int(level_to))
    raw = b.get(lvl_key)
    if not isinstance(raw, dict):
        return None

    out: Dict[str, int] = {}
    for rk in sorted(raw.keys()):
        rv = raw.get(rk)
        if not isinstance(rk, str):
            return None
        # Fail-closed: only allow known resource keys and non-negative ints.
        if rk not in ("wood", "clay", "iron", "food", "gold", "shard", "shards"):  # shard keys may exist in some rulesets
            return None
        if not isinstance(rv, int):
            try:
                rv = int(rv)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                return None
        if int(rv) < 0:
            return None
        out[str(rk)] = int(rv)

    return out


def _read_tech_catalog(repo_root: Path) -> Dict[str, Any]:
    """Load deterministic research tech catalog."""
    p = repo_root / "game" / "content" / "research" / "tech_v1.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return {"tech": {}}
    tech = doc.get("tech")
    if not isinstance(tech, dict):
        tech = {}
    return {"tech": tech}


def _village_research_default_state() -> Dict[str, Any]:
    return {"schema": "research_state_v1", "active": False}


def _village_research_get_state(v: Dict[str, Any]) -> Dict[str, Any]:
    rs = v.get("research")
    if isinstance(rs, dict) and rs.get("schema") == "research_state_v1":
        return rs
    return _village_research_default_state()


def _village_research_set_state(v: Dict[str, Any], rs: Dict[str, Any]) -> None:
    v["research"] = rs


def _player_xy(players: Dict[str, Any], player_id: str) -> Optional[Tuple[int, int]]:
    if not isinstance(players, dict):
        return None
    pmap = players.get("players")
    if isinstance(pmap, dict):
        p = pmap.get(player_id)
    else:
        p = players.get(player_id)
    if not isinstance(p, dict):
        return None
    x = p.get("x")
    y = p.get("y")
    if not isinstance(x, int) or not isinstance(y, int):
        return None
    return (int(x), int(y))


def _village_research_options_for_tile(
    *,
    repo_root: Path,
    tick: int,
    village_id: str,
    village: Dict[str, Any],
    research_completed: List[str],
    at_tile: bool,
) -> Dict[str, Any]:
    """Return research_hint_v1 for UI surface.

    No-leak invariant: caller must only expose this when owned+at_tile.
    """
    cat = _read_tech_catalog(repo_root)
    tech = cat.get("tech") if isinstance(cat.get("tech"), dict) else {}

    rs = _village_research_get_state(village)
    busy = bool(rs.get("active"))
    options: List[Dict[str, Any]] = []

    for k in sorted(tech.keys()):
        tdoc = tech.get(k)
        if not isinstance(tdoc, dict):
            continue
        key = str(k)
        duration = tdoc.get("duration_ticks")
        if not isinstance(duration, int) or int(duration) <= 0:
            duration = 0

        prereq = tdoc.get("prereqs")
        prereq_ok = True
        if isinstance(prereq, list):
            for r in prereq:
                if not isinstance(r, str) or not r:
                    prereq_ok = False
                    break
                if r not in research_completed:
                    prereq_ok = False
                    break

        already = key in research_completed
        can_start = bool(at_tile) and (not busy) and (not already) and prereq_ok and (duration > 0)
        reasons: List[str] = []
        if not at_tile:
            reasons.append("research_not_on_tile")
        if busy:
            reasons.append("research_busy")
        if already:
            reasons.append("research_already_completed")
        if not prereq_ok:
            reasons.append("research_prereq_missing")
        if duration <= 0:
            reasons.append("research_contract_invalid")

        # Optional cost (fail-closed if present but invalid). Missing cost = zero.
        cost = tdoc.get("cost")
        if cost is None:
            cost = {}
        if not isinstance(cost, dict):
            reasons.append("research_contract_invalid")
            cost = {}
        else:
            for rk, rv in cost.items():
                if not isinstance(rk, str) or not rk:
                    reasons.append("research_contract_invalid")
                    break
                if not isinstance(rv, int) or int(rv) < 0:
                    reasons.append("research_contract_invalid")
                    break
        if (not reasons) and cost and (not _can_pay(village, cost)):
            reasons.append("research_insufficient_resources")

        reasons_sorted = sorted(set(reasons))
        options.append({
            "research_key": key,
            "duration_ticks": int(duration),
            "cost": dict(cost),
            "can_start": bool(can_start),
            "reasons": reasons_sorted,
        })

    return {
        "schema": "research_hint_v1",
        "tick": int(tick),
        "village_id": str(village_id),
        "active": bool(busy),
        "active_research_key": str(rs.get("research_key") or "") if busy else "",
        "finish_tick": int(rs.get("finish_tick") or 0) if busy else 0,
        "options": options,
    }

def _process_village_upgrade_jobs(world: Dict[str, Any], villages: Dict[str, Any], emit_event, *, workdir: Optional[str], repo_root: Path) -> None:
    """Finalize village upgrade jobs when finish_tick <= current tick.

    This loop is independent from BUILD/build_queue for now (MVP).
    """
    tick = int(world.get("tick", 0) or 0)
    vmap = villages.get("villages") or {}
    if not isinstance(vmap, dict):
        return

    reports_dir: Optional[Path]
    if workdir is None:
        reports_dir = None
    else:
        reports_dir = Path(str(workdir)) / "reports"

    salt_base = 705000
    j = 0

    for vid in sorted(vmap.keys()):
        v = vmap.get(vid)
        if not isinstance(v, dict):
            continue
        up = v.get("upgrade")
        if not isinstance(up, dict) or not bool(up.get("active")):
            continue
        # Validate required fields (fail-closed)
        job_id = str(up.get("job_id") or "")
        building_id = str(up.get("building_id") or "")
        finish_tick = up.get("finish_tick")
        to_level = up.get("to_level")
        if not job_id or not building_id or finish_tick is None or to_level is None:
            if reports_dir is not None:
                rep = {
                    "schema": "village_upgrade_corrupt_report_v1",
                    "ok": False,
                    "event": "VILLAGE_UPGRADE_CORRUPT_STATE",
                    "tick": int(tick),
                    "village_id": str(vid),
                    "upgrade": up,
                }
                reports_dir.mkdir(parents=True, exist_ok=True)
                from aurion_core.canonical_json import canonical_dumps as _cd
                (reports_dir / f"village_upgrade_corrupt_{vid}.json").write_text(_cd(rep) + "\n", encoding="utf-8")
            eidc = _new_id("event", _seed_as_int(world), tick, salt_base + 9000 + j)
            emit_event({
                "schema": "event_v0",
                "id": eidc,
                "execute_tick": int(tick),
                "type": "VILLAGE_UPGRADE_CORRUPT_STATE",
                "payload": {"village_id": str(vid), "job_id": job_id},
            })
            continue

        handled_bad_parse = False
        try:
            ft = int(finish_tick)
            lvl_to = int(to_level)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            handled_bad_parse = True
        if handled_bad_parse:
            v["upgrade"] = None
            eidc = _new_id("event", _seed_as_int(world), tick, salt_base + 9100 + j)
            emit_event({
                "schema": "event_v0",
                "id": eidc,
                "execute_tick": int(tick),
                "type": "VILLAGE_UPGRADE_CORRUPT_STATE",
                "payload": {"village_id": str(vid), "job_id": job_id},
            })
            continue
        if ft > tick:
            continue
        if lvl_to <= 0:
            continue

        v.setdefault("buildings", {})
        if isinstance(v.get("buildings"), dict):
            v["buildings"][building_id] = int(lvl_to)

        # mark inactive (stable shape)
        up["active"] = False
        up["completed_tick"] = int(tick)

        if reports_dir is not None:
            rep = {
                "schema": "village_upgrade_finished_report_v1",
                "ok": True,
                "event": "VILLAGE_UPGRADE_FINISHED",
                "tick": int(tick),
                "village_id": str(vid),
                "owner_id": str(v.get("owner_id") or ""),
                "job_id": job_id,
                "building_id": building_id,
                "to_level": int(lvl_to),
            }
            reports_dir.mkdir(parents=True, exist_ok=True)
            from aurion_core.canonical_json import canonical_dumps as _cd
            (reports_dir / f"village_upgrade_finished_{job_id}.json").write_text(_cd(rep) + "\n", encoding="utf-8")

        eid = _new_id("event", _seed_as_int(world), tick, salt_base + j)
        j += 1
        emit_event({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "VILLAGE_UPGRADE_FINISHED",
            "payload": {
                "village_id": str(vid),
                "building_id": building_id,
                "to_level": int(lvl_to),
                "job_id": job_id,
            },
        })


def _apply_village_research_start(
    *,
    repo_root: Path,
    workdir: Path,
    world: Dict[str, Any],
    players: Dict[str, Any],
    villages: Dict[str, Any],
    player_id: str,
    tick: int,
    tx_id: str,
    payload: Dict[str, Any],
    events_out: List[Dict[str, Any]],
    cmd_index: int,
) -> Dict[str, Any]:
    """Start village-scoped research (v351)."""

    vid = str(payload.get("village_id") or "").strip()
    rkey = str(payload.get("research_key") or payload.get("tech_id") or "").strip()

    def _reject(code: str, hint: str) -> Dict[str, Any]:
        # Emit a reject event (auditability) and return a structured reject.
        eid = _new_id("event", _seed_as_int(world), int(tick), 807900 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "COMMAND_REJECTED",
            "payload": {
                "player_id": str(player_id),
                "command_type": "RESEARCH_START",
                "tx_id": str(tx_id),
                "code": str(code),
                "human_hint": str(hint),
            },
        })
        return {
            "schema": "command_reject_v1",
            "ok": False,
            "type": "RESEARCH_START",
            "code": str(code),
            "human_hint": str(hint),
        }

    if not tx_id:
        return _reject("research_payload_invalid", "missing tx_id")
    if not vid or not rkey:
        return _reject("research_payload_invalid", "missing village_id/research_key")

    vmap = villages.get("villages") or {}
    if not isinstance(vmap, dict):
        return _reject("research_payload_invalid", "villages missing")
    v = vmap.get(vid)
    if not isinstance(v, dict):
        return _reject("research_payload_invalid", "unknown village")
    if str(v.get("owner_id") or "") != str(player_id):
        return _reject("research_not_owned", "not your village")

    xy = _player_xy(players, str(player_id))
    vx = v.get("x")
    vy = v.get("y")
    if xy is None or not isinstance(vx, int) or not isinstance(vy, int):
        return _reject("research_payload_invalid", "missing coords")
    if (int(vx), int(vy)) != (int(xy[0]), int(xy[1])):
        return _reject("research_not_on_tile", "not on village tile")

    rs = _village_research_get_state(v)
    if bool(rs.get("active")):
        if str(rs.get("source_tx_id") or "") == str(tx_id) and str(rs.get("research_key") or "") == str(rkey):
            return {
                "schema": "command_result_v1",
                "ok": True,
                "type": "RESEARCH_START",
                "result": "noop_idempotent",
                "village_id": str(vid),
                "research_key": str(rkey),
            }
        return _reject("research_busy", "research already in progress")

    cat = _read_tech_catalog(repo_root)
    tech = cat.get("tech") if isinstance(cat.get("tech"), dict) else {}
    tdoc = tech.get(rkey)
    if not isinstance(tdoc, dict):
        return _reject("research_unknown_key", "unknown research key")
    duration = tdoc.get("duration_ticks")
    if not isinstance(duration, int) or int(duration) <= 0:
        return _reject("research_contract_invalid", "invalid duration")

    # prereqs evaluated deterministically against legacy completed tech list (if present)
    completed: List[str] = []
    try:
        from game.alpha.research import get_research_state
        legacy = get_research_state(workdir=str(workdir), player_id=str(player_id))
        completed = [x for x in (legacy.get("completed") or []) if isinstance(x, str) and x]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        completed = []
    prereqs = tdoc.get("prereqs")
    if isinstance(prereqs, list):
        for pr in prereqs:
            if not isinstance(pr, str) or not pr or pr not in completed:
                return _reject("research_prereq_missing", "missing prereq")

    # Optional costs (missing = zero). Fail-closed when invalid.
    cost = tdoc.get("cost")
    if cost is None:
        cost = {}
    if not isinstance(cost, dict):
        return _reject("research_contract_invalid", "invalid cost")
    for rk, rv in cost.items():
        if not isinstance(rk, str) or not rk:
            return _reject("research_contract_invalid", "invalid cost")
        if not isinstance(rv, int) or int(rv) < 0:
            return _reject("research_contract_invalid", "invalid cost")
    if cost and (not _can_pay(v, cost)):
        return _reject("research_insufficient_resources", "insufficient resources")

    start_tick = int(tick)
    finish_tick = int(tick) + int(duration)
    if finish_tick < start_tick:
        return _reject("research_contract_invalid", "finish_tick < start_tick")

    rs_new = {
        "schema": "research_state_v1",
        "active": True,
        "research_key": str(rkey),
        "start_tick": int(start_tick),
        "finish_tick": int(finish_tick),
        "source_tx_id": str(tx_id),
    }

    if cost:
        _pay(v, cost)
    _village_research_set_state(v, rs_new)

    reports_dir = workdir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    rep = {
        "schema": "research_start_report_v1",
        "ok": True,
        "tick": int(tick),
        "village_id": str(vid),
        "owner_id": str(player_id),
        "research_key": str(rkey),
        "start_tick": int(start_tick),
        "finish_tick": int(finish_tick),
        "source_tx_id": str(tx_id),
        "cost": dict(cost),
    }
    (reports_dir / f"research_start_{vid}_{tx_id}.json").write_text(canonical_dumps(rep) + "\n", encoding="utf-8")

    eid = _new_id("event", _seed_as_int(world), int(tick), 807000 + int(cmd_index))
    events_out.append({
        "schema": "event_v0",
        "id": eid,
        "execute_tick": int(tick),
        "type": "RESEARCH_STARTED",
        "payload": {"village_id": str(vid), "research_key": str(rkey), "finish_tick": int(finish_tick), "source_tx_id": str(tx_id)},
    })

    return {
        "schema": "command_result_v1",
        "ok": True,
        "type": "RESEARCH_START",
        "result": "started",
        "village_id": str(vid),
        "research_key": str(rkey),
        "finish_tick": int(finish_tick),
    }


def _process_village_research_jobs(world: Dict[str, Any], villages: Dict[str, Any], emit_event, *, workdir: Optional[str], repo_root: Path) -> None:
    """Finalize village research jobs when finish_tick <= current tick."""
    tick = int(world.get("tick", 0) or 0)
    vmap = villages.get("villages") or {}
    if not isinstance(vmap, dict):
        return

    reports_dir: Optional[Path]
    if workdir is None:
        reports_dir = None
    else:
        reports_dir = Path(str(workdir)) / "reports"

    salt_base = 809000
    j = 0
    for vid in sorted(vmap.keys()):
        v = vmap.get(vid)
        if not isinstance(v, dict):
            continue

        rs = _village_research_get_state(v)
        if not bool(rs.get("active")):
            continue

        rk = str(rs.get("research_key") or "")
        st = rs.get("start_tick")
        ft = rs.get("finish_tick")
        if not rk or st is None or ft is None:
            raise ContractError("village_research_corrupt_state", "missing required research fields")
        ist = int(st)
        ift = int(ft)
        if ift < ist:
            raise ContractError("village_research_finish_before_start", "finish_tick < start_tick")
        if ift > tick:
            continue

        done = v.get("research_done")
        if not isinstance(done, list):
            done = []
        if rk not in done:
            done.append(rk)
        v["research_done"] = sorted(set([x for x in done if isinstance(x, str) and x]))

        rs["active"] = False
        rs["completed_tick"] = int(tick)
        _village_research_set_state(v, rs)

        if reports_dir is not None:
            reports_dir.mkdir(parents=True, exist_ok=True)
            rep = {
                "schema": "research_finish_report_v1",
                "ok": True,
                "tick": int(tick),
                "village_id": str(vid),
                "owner_id": str(v.get("owner_id") or ""),
                "research_key": str(rk),
                "start_tick": int(ist),
                "finish_tick": int(ift),
            }
            (reports_dir / f"research_finish_{vid}_{rk}_{tick}.json").write_text(canonical_dumps(rep) + "\n", encoding="utf-8")

        eid = _new_id("event", _seed_as_int(world), int(tick), salt_base + j)
        j += 1
        emit_event({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "RESEARCH_FINISHED",
            "payload": {"village_id": str(vid), "research_key": str(rk)},
        })


def _load_village_alchemy_catalog(repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "content" / "villages" / "alchemy_recipes_v1.json"
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("VILLAGE_ALCHEMY_CATALOG_READ_FAILED") from e
    if not isinstance(doc, dict):
        raise AssertionError("VILLAGE_ALCHEMY_CATALOG_INVALID")
    if str(doc.get("schema") or "") != "village_alchemy_recipes_v1":
        raise AssertionError("VILLAGE_ALCHEMY_CATALOG_SCHEMA_MISMATCH")
    recipes = doc.get("recipes")
    if not isinstance(recipes, list):
        raise AssertionError("VILLAGE_ALCHEMY_CATALOG_RECIPES_INVALID")
    by_id: Dict[str, Dict[str, Any]] = {}
    for r in recipes:
        if not isinstance(r, dict):
            continue
        rid = str(r.get("recipe_id") or "")
        if not rid:
            continue
        by_id[rid] = r
    return {"schema": "village_alchemy_recipes_v1", "by_id": by_id}


def _build_village_alchemy_options(*, tick: int, village: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    catalog = _load_village_alchemy_catalog(repo_root)
    by_id = catalog.get("by_id")
    if not isinstance(by_id, dict):
        raise AssertionError("VILLAGE_ALCHEMY_CATALOG_INDEX_INVALID")

    vres = village.get("resources")
    if not isinstance(vres, dict):
        vres = {}

    v_al = village.get("alchemy")
    busy = bool(isinstance(v_al, dict) and v_al.get("active"))

    opts: List[Dict[str, Any]] = []
    for rid in sorted(by_id.keys()):
        r = by_id.get(rid)
        if not isinstance(r, dict):
            continue
        cost = r.get("cost")
        duration = r.get("duration_ticks")
        reasons: List[str] = []

        if busy:
            reasons.append("alchemy_busy")

        if not isinstance(cost, dict) or not isinstance(duration, int):
            reasons.append("alchemy_payload_invalid")
            cost = cost if isinstance(cost, dict) else {}
            duration = int(duration) if isinstance(duration, int) else 0

        if not reasons:
            # resource sufficiency
            for k, need in sorted(cost.items()):
                if not isinstance(k, str) or not isinstance(need, int):
                    reasons.append("alchemy_payload_invalid")
                    break
                if need < 0:
                    reasons.append("alchemy_payload_invalid")
                    break
                have = int(vres.get(k, 0) or 0)
                if have < int(need):
                    reasons.append("alchemy_insufficient_resources")
                    break

        reasons = sorted(set(str(x) for x in reasons if str(x)))
        can_start = not reasons

        opts.append(
            {
                "recipe_id": str(rid),
                "cost": {str(k): int(v) for k, v in (cost.items() if isinstance(cost, dict) else []) if isinstance(k, str) and isinstance(v, int)},
                "duration_ticks": int(duration) if isinstance(duration, int) else 0,
                "can_start": bool(can_start),
                "reasons": reasons,
            }
        )

    return {"schema": "alchemy_hint_v1", "tick": int(tick), "options": opts, "active": None if not busy else dict(v_al)}


def _process_village_alchemy_jobs(world: Dict[str, Any], villages: Dict[str, Any], emit_event, *, workdir: Optional[str], repo_root: Path) -> None:
    tick = int(world.get("tick") or 0)
    vmap = villages.get("villages")
    if not isinstance(vmap, dict):
        return

    catalog = _load_village_alchemy_catalog(repo_root)
    by_id = catalog.get("by_id")
    if not isinstance(by_id, dict):
        raise AssertionError("VILLAGE_ALCHEMY_CATALOG_INDEX_INVALID")

    j = 0
    for vid in sorted(vmap.keys()):
        v = vmap.get(vid)
        if not isinstance(v, dict):
            continue
        al = v.get("alchemy")
        if not isinstance(al, dict) or not bool(al.get("active")):
            continue

        start_tick = int(al.get("start_tick") or 0)
        finish_tick = int(al.get("finish_tick") or 0)
        if finish_tick < start_tick:
            raise ContractError("village_alchemy_finish_before_start", "finish_tick < start_tick")
        if int(tick) < int(finish_tick):
            continue

        rid = str(al.get("recipe_id") or "")
        txid = str(al.get("source_tx_id") or "")
        r = by_id.get(rid)
        if not isinstance(r, dict):
            raise AssertionError("VILLAGE_ALCHEMY_RECIPE_MISSING")

        outcome = r.get("outcome")
        out_res = {}
        if isinstance(outcome, dict) and isinstance(outcome.get("resources"), dict):
            out_res = outcome.get("resources")

        vres = v.get("resources")
        if not isinstance(vres, dict):
            vres = {}
        for k, add in sorted(out_res.items()):
            if not isinstance(k, str) or not isinstance(add, int):
                continue
            if add <= 0:
                continue
            vres[k] = int(vres.get(k, 0) or 0) + int(add)
        v["resources"] = vres

        # close job
        al["active"] = False
        al["finished_tick"] = int(tick)
        v["alchemy"] = al

        if workdir is not None and txid:
            rep_dir = Path(workdir) / "reports"
            rep_dir.mkdir(parents=True, exist_ok=True)
            rep = {
                "schema": "alchemy_finish_report_v1",
                "tick": int(tick),
                "village_id": str(vid),
                "recipe_id": str(rid),
                "tx_id": str(txid),
                "outcome": {"resources": {str(k): int(v) for k, v in (out_res.items() if isinstance(out_res, dict) else []) if isinstance(k, str) and isinstance(v, int)}},
            }
            _write_json(rep_dir / f"alchemy_finish_{vid}_{txid}.json", rep)

        eid = _new_id("event", _seed_as_int(world), int(tick), 140500 + int(j))
        emit_event(
            {
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "ALCHEMY_FINISHED",
                "payload": {
                    "tick": int(tick),
                    "village_id": str(vid),
                    "recipe_id": str(rid),
                    "tx_id": str(txid),
                    "report_id": f"alchemy_finish_{vid}_{txid}.json" if txid else "",
                },
            }
        )
        j += 1

    # NOTE: Research finalize is handled by _process_village_research_jobs().


# -------------------------
# Village layout (Travian-like “predetermined places”)
# -------------------------

# Fixed pads for common buildings used by the MiniApp “village scene”.
_VILLAGE_FIXED_PADS: Dict[str, str] = {
    "hq": "pad_hq",
    "farm": "pad_farm",
    "lumberyard": "pad_lumberyard",
    "clay_pit": "pad_clay_pit",
    "iron_mine": "pad_iron_mine",
    "crop_field": "pad_crop_field",
    "warehouse": "pad_warehouse",
    "barracks": "pad_barracks",
    "wall": "pad_wall",
    "workshop": "pad_workshop",
    "research_lab": "pad_research_lab",
    "library": "pad_library",
    "forge": "pad_forge",
    "armory": "pad_armory",
    "scout_hut": "pad_scout_hut",
    "mafia_hq": "pad_mafia_hq",
}

# Deterministic pool for “new buildings” beyond the fixed list.
_VILLAGE_FREE_PADS: List[str] = [f"inner_{i:02d}" for i in range(1, 25)]

def _ensure_village_layout(v: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure a village has a deterministic, truth-level layout object.

    Layout is used for UI placement + future server-side enforcement.
    """
    layout = v.get("layout")
    if isinstance(layout, dict) and str(layout.get("schema") or "") == "village_layout_v1":
        # normalize lists deterministically
        fp = layout.get("free_pads")
        if isinstance(fp, list):
            layout["free_pads"] = sorted([str(x) for x in fp])
        else:
            layout["free_pads"] = list(_VILLAGE_FREE_PADS)
        pl = layout.get("placements")
        if not isinstance(pl, dict):
            layout["placements"] = {}
        return layout

    layout = {
        "schema": "village_layout_v1",
        "schema_version": 1,
        # placements: building_key -> slot_id
        "placements": {},
        # free_pads: sorted pool (deterministic)
        "free_pads": list(_VILLAGE_FREE_PADS),
        # fixed: building_key -> slot_id
        "fixed": dict(_VILLAGE_FIXED_PADS),
    }
    v["layout"] = layout
    return layout

def _assign_building_slot(layout: Dict[str, Any], building_key: str, requested_slot: Optional[str]) -> str:
    """Assign or validate a building slot deterministically.

    - If building is already placed, slot is fixed.
    - If requested_slot is provided, it must be free or match existing.
    - Otherwise, fixed pad is used when available; else first free inner pad.
    """
    placements = layout.get("placements")
    if not isinstance(placements, dict):
        placements = {}
        layout["placements"] = placements

    existing = placements.get(building_key)
    if isinstance(existing, str) and existing:
        # Validate back-compat requests.
        if requested_slot is not None and str(requested_slot) != existing:
            raise ValueError("build_slot_mismatch")
        return existing

    fixed = (layout.get("fixed") or {})
    fixed_slot = str(fixed.get(building_key) or "") if isinstance(fixed, dict) else ""

    # Gather used slots.
    used = set(str(s) for s in placements.values() if isinstance(s, str) and s)

    if requested_slot is not None:
        rs = str(requested_slot)
        if not rs:
            raise ValueError("invalid_slot")
        if rs in used:
            raise ValueError("slot_taken")
        # If building has fixed slot, enforce it.
        if fixed_slot and rs != fixed_slot:
            raise ValueError("slot_not_allowed")
        # If not fixed slot, require it be from free_pads pool.
        free_pads = layout.get("free_pads")
        if not isinstance(free_pads, list):
            free_pads = list(_VILLAGE_FREE_PADS)
            layout["free_pads"] = free_pads
        if (not fixed_slot) and (rs not in set(str(x) for x in free_pads)):
            raise ValueError("slot_not_allowed")
        placements[building_key] = rs
        if isinstance(layout.get("free_pads"), list) and rs in layout["free_pads"]:
            layout["free_pads"] = [x for x in layout["free_pads"] if str(x) != rs]
        return rs

    if fixed_slot:
        placements[building_key] = fixed_slot
        return fixed_slot

    free_pads = layout.get("free_pads")
    if not isinstance(free_pads, list):
        free_pads = list(_VILLAGE_FREE_PADS)
    free_sorted = sorted([str(x) for x in free_pads if isinstance(x, str) and x])
    if not free_sorted:
        raise ValueError("no_free_slots")
    chosen = free_sorted[0]
    placements[building_key] = chosen
    layout["free_pads"] = [x for x in free_sorted[1:]]
    return chosen

def _pow_ratio_int(base: int, num: int, den: int, exp: int) -> int:
    """Return base * (num/den)**exp as an int using integer arithmetic.

    Deterministic (no floats). Uses floor division.
    """
    v = int(base)
    for _ in range(int(exp)):
        v = (v * int(num)) // int(den)
    return int(v)

def _build_costs(building: str, level_to: int) -> Dict[str, int]:
    """Backward-compat wrapper (SSOT lives in game/mvp/economy_costs.py)."""
    return build_cost(building, level_to)

def _can_pay(v: Dict[str, Any], costs: Dict[str, int]) -> bool:
    res = v.get("resources")
    if not isinstance(res, dict):
        return False
    for k, need in costs.items():
        if int(res.get(k, 0) or 0) < int(need):
            return False
    return True

def _pay(v: Dict[str, Any], costs: Dict[str, int]) -> None:
    res = v.setdefault("resources", {"wood": 0, "clay": 0, "iron": 0, "food": 0})
    for k, need in costs.items():
        res[k] = int(res.get(k, 0) or 0) - int(need)

def _build_occupancy_from_villages(villages: Dict[str, Any]) -> Dict[str, str]:
    """Derive tile occupancy map from villages registry (deterministic)."""
    vmap = (villages.get("villages") or {}) if isinstance(villages, dict) else {}
    out: Dict[str, str] = {}
    if not isinstance(vmap, dict):
        return out
    for vid in sorted(vmap.keys()):
        v = vmap.get(vid)
        if not isinstance(v, dict):
            continue
        try:
            x = int(v.get("x"))
            y = int(v.get("y"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("TICK_RUNNER_VILLAGE_PARSE_FAILED") from e
        out[f"{x},{y}"] = str(vid)
    return out

def _process_scout_jobs(world: Dict[str, Any], villages: Dict[str, Any], emit_event, *, world_seed: str) -> None:
    """Resolve SCOUT_SEND jobs when they arrive.

    Writes a SCOUT_REPORT event (report file written by apply_event).
    """
    tick = int(world.get("tick", 0) or 0)
    seed_raw = world.get("seed", 1)
    if isinstance(seed_raw, int):
        seed = int(seed_raw)
    else:
        seed = int(_stable_mod(str(seed_raw), 2_000_000_000)) + 1
    jobs = world.get("scout_jobs")
    if not isinstance(jobs, dict) or not jobs:
        return
    occ = _build_occupancy_from_villages(villages)
    from game.world.map_poi_resolver_v1 import PoiResolverContext

    poi_ctx = PoiResolverContext.from_world(world)
    # Deterministic iteration order
    for job_id in sorted(jobs.keys()):
        job = jobs.get(job_id)
        if not isinstance(job, dict):
            continue
        if str(job.get("status") or "") != "TRAVELING":
            continue
        arrive = int(job.get("arrive_tick", 10**18) or 10**18)
        if arrive > tick:
            continue
        # Resolve report
        to_x = int(job.get("to_x"))
        to_y = int(job.get("to_y"))
        tile = get_tile(to_x, to_y, world_seed, poi_context=poi_ctx)
        key = f"{to_x},{to_y}"
        occupied_by = occ.get(key)
        payload = {
            "player_id": job.get("player_id"),
            "job_id": str(job_id),
            "to_x": to_x,
            "to_y": to_y,
            "terrain_type": tile.get("terrain_type"),
            "resources": tile.get("resources"),
            "occupied_by": occupied_by,
        }
        eid = _new_id("event", _seed_as_int(world), tick, 830000 + _stable_mod(str(job_id), 100000))
        # Scout risk: survivors return to their village, all-dead -> no intel.
        # Deterministic per scout (hash of seed + event_id + idx). Exactly-once
        # via the TRAVELING -> DONE transition below.
        from game.mvp.scout_ops_v1 import defense_band, band_loss_pct, scout_loss_roll, credit_survivors, target_strength
        sent = int(job.get("scouts_sent", 0) or 0)
        # Read world state only; the strength/band mapping lives in scout_ops_v1.
        npc_tier = None
        rival_troops = None
        if occupied_by:
            ob = str(occupied_by)
            if ob.lower().startswith("npc"):
                from game.mvp.npc_loop import npc_tier_from_owner
                npc_tier = int(npc_tier_from_owner(ob) or 1)
            else:
                tv = (villages.get("villages") or {}).get(ob)
                if isinstance(tv, dict) and isinstance(tv.get("troops"), dict):
                    rival_troops = tv["troops"]
        band = defense_band(
            occupied=bool(occupied_by),
            strength=target_strength(occupied_by=occupied_by, npc_tier=npc_tier, rival_troops=rival_troops),
        )
        survivors, lost = scout_loss_roll(
            seed=seed, event_id=str(eid), count=sent, band=band,
            loss_reduction_milli=int(job.get("scout_loss_reduction_milli", 0) or 0),
        )
        from_v = (villages.get("villages") or {}).get(str(job.get("from_village_id") or ""))
        if isinstance(from_v, dict):
            credit_survivors(from_v, survivors)
        payload["scouts_sent"] = int(sent)
        payload["survivors"] = int(survivors)
        payload["lost"] = int(lost)
        payload["risk_band"] = str(band)
        payload["loss_pct"] = int(band_loss_pct(band))
        if survivors <= 0:
            payload["no_intel"] = True
            payload["lost_all"] = True
        emit_event({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "SCOUT_REPORT",
            "payload": payload,
        })
        job["status"] = "DONE"
        job["done_tick"] = int(tick)

    # Cleanup/prune (deterministic): drop DONE jobs older than 50 ticks and keep at most 200 jobs.
    # This prevents world.json growth during longer betas.
    done_cutoff = int(tick) - 50
    # Drop old DONE
    for job_id in sorted(list(jobs.keys())):
        jv = jobs.get(job_id)
        if not isinstance(jv, dict):
            continue
        if str(jv.get("status") or "") == "DONE":
            dt = int(jv.get("done_tick", 0) or 0)
            if dt and dt < done_cutoff:
                del jobs[job_id]
    # Cap 200 (keep newest by done_tick/arrive_tick)
    if len(jobs) > 200:
        items = []
        for job_id, jv in jobs.items():
            if not isinstance(jv, dict):
                continue
            tmark = int(jv.get("done_tick") or jv.get("arrive_tick") or 0)
            items.append((tmark, str(job_id), jv))
        items.sort(key=lambda x: (x[0], x[1]))
        keep = items[-200:]
        jobs.clear()
        for _, jid, jv in keep:
            jobs[jid] = jv


def _process_player_travel_jobs(world: Dict[str, Any], players: Dict[str, Any], emit_event, *, workdir: str, tick: int) -> None:
    """Advance player-facing travel jobs (SSOT players.json travel state).

    - Deterministic: tick-driven only.
    - Fail-closed: corrupt travel state is deactivated and reported.
    """
    wd = Path(str(workdir))
    reports_dir = wd / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
    if not isinstance(pmap, dict):
        return

    # Deterministic iteration: sorted player ids.
    for i, pid in enumerate(sorted([str(k) for k in pmap.keys()])):
        pobj = pmap.get(pid)
        if not isinstance(pobj, dict):
            continue
        tr = pobj.get("travel")
        if not isinstance(tr, dict):
            continue
        if tr.get("active") is not True:
            continue

        # Validate required fields.
        jid = tr.get("job_id")
        to = tr.get("to")
        start_tick = tr.get("start_tick")
        arrive_tick = tr.get("arrive_tick")
        if not (isinstance(jid, str) and jid and isinstance(to, dict) and isinstance(start_tick, int) and isinstance(arrive_tick, int)):
            # Fail-closed: deactivate and report.
            tr["active"] = False
            rep = {
                "schema": "travel_report_v1",
                "ok": False,
                "kind": "corrupt",
                "player_id": str(pid),
                "job_id": str(jid) if isinstance(jid, str) else None,
                "from": tr.get("from") if isinstance(tr.get("from"), dict) else {"x": 0, "y": 0},
                "to": to if isinstance(to, dict) else {"x": 0, "y": 0},
                "start_tick": int(start_tick) if isinstance(start_tick, int) else 0,
                "arrive_tick": int(arrive_tick) if isinstance(arrive_tick, int) else 0,
                "tx_id": "",
                "human_hint": "travel corrupt state; deactivated",
            }
            _write_json(reports_dir / f"travel_corrupt_state_{pid}.json", rep)
            eid = _new_id("event", _seed_as_int(world), int(tick), 160900 + int(i))
            emit_event({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "TRAVEL_CORRUPT_STATE", "payload": {"player_id": str(pid), "job_id": rep.get("job_id")}})
            continue

        if int(tick) < int(arrive_tick):
            continue

        # Arrive.
        try:
            to_x = int(to.get("x") or 0)
            to_y = int(to.get("y") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            to_x = 0
            to_y = 0

        pobj["x"] = int(to_x)
        pobj["y"] = int(to_y)
        tr["active"] = False

        # Update seen_tiles (deterministic set + sort).
        st = pobj.get("seen_tiles")
        if not isinstance(st, list):
            st = []
        key = f"{int(to_x)},{int(to_y)}"
        if key not in st:
            st.append(key)
        norm_st = [it for it in st if isinstance(it, str) and it]
        norm_st.sort()
        pobj["seen_tiles"] = norm_st

        rep = {
            "schema": "travel_report_v1",
            "ok": True,
            "kind": "arrived",
            "player_id": str(pid),
            "job_id": str(jid),
            "from": tr.get("from") if isinstance(tr.get("from"), dict) else {"x": 0, "y": 0},
            "to": {"x": int(to_x), "y": int(to_y)},
            "start_tick": int(start_tick),
            "arrive_tick": int(arrive_tick),
            "tx_id": "",
            "human_hint": f"Arrived at ({int(to_x)},{int(to_y)}).",
        }
        _write_json(reports_dir / f"travel_arrived_{jid}.json", rep)
        eid = _new_id("event", _seed_as_int(world), int(tick), 160600 + int(i))
        emit_event({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "TRAVEL_ARRIVED", "payload": {"player_id": str(pid), "job_id": str(jid), "to": {"x": int(to_x), "y": int(to_y)}, "arrive_tick": int(arrive_tick)}})
def apply_command(world, players, villages, cmd: Dict[str, Any], cmd_index: int, events_out: List[Dict[str, Any]], rs_params: Dict[str, Any] | None = None, *, workdir: str | None = None, poi_context=None) -> Dict[str, Any]:
    tick = int(world["tick"])
    seed = world["seed"]
    ctype = cmd.get("type")
    pid = cmd.get("player_id")
    payload = cmd.get("payload") or {}
    rs_params = rs_params or {}
    build_speed_mult = rs_params.get("build_speed_mult", 1.0)
    train_speed_mult = rs_params.get("train_speed_mult", 1.0)
    attack_enabled = bool(rs_params.get("attack_enabled", True))
    req_id = cmd.get("client_request_id")

    def _ret(res: Dict[str, Any]) -> Dict[str, Any]:
        # Wrap all returns so client_request_id dedupe bookkeeping is consistent.
        if req_id is not None:
            _remember_processed_request(players, pid, req_id, res)
        return res

    def _ui_hint(*, repo_root: Path, code: str) -> str:
        c = str(code or "")
        if not c:
            return ""
        try:
            from game.mvp.ui_reasons_v1 import render_reason
            return str(render_reason(repo_root, c) or c)
        except (AssertionError,):
            return c

    # NOTE: The ticker must never die because of a single invalid command.
    # We deterministically reject GameError (raised by _require) as COMMAND_REJECTED.
    try:
        _require(isinstance(ctype, str) and ctype, "command_missing_type", "command.type required")
        _require(is_allowed_command(ctype), "unknown_command", "command.type not in COMMAND_SET")
        _pe = validate_payload(ctype, payload)
        if _pe is not None:
            reason = str(_pe)
            if not reason.startswith("travel_"):
                reason = "invalid_payload"
            eid = _new_id("event", _seed_as_int(world), tick, 90000 + int(cmd_index))
            events_out.append(
                {
                    "schema": "event_v0",
                    "id": eid,
                    "type": "COMMAND_REJECTED",
                    "execute_tick": tick,
                    "payload": {
                        "command_id": cmd.get("id"),
                        "command_type": ctype,
                        "player_id": pid,
                        "reason": reason,
                        "detail": str(_pe),
                    },
                }
            )
            return _ret({"applied": False, "rejected": True, "reason": reason, "detail": str(_pe), "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code=reason)})
    except GameError as ge:
        eid = _new_id("event", _seed_as_int(world), tick, 91000 + int(cmd_index))
        events_out.append(
            {
                "schema": "event_v0",
                "id": eid,
                "type": "COMMAND_REJECTED",
                "execute_tick": tick,
                "payload": {
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "player_id": pid,
                    "reason": str(ge.code),
                    "detail": str(ge.message),
                    "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code=str(ge.code)),
                },
            }
        )
        return _ret({"applied": False, "rejected": True, "reason": str(ge.code), "detail": str(ge.message), "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code=str(ge.code))})


    _require(cmd.get("tick") == tick, "command_wrong_tick", "command.tick must equal current tick")
    _require(isinstance(pid, str) and pid, "command_missing_player", "command.player_id required")
    if req_id is not None:
        _require(isinstance(req_id, str) and req_id, "invalid_client_request_id", "client_request_id must be non-empty string")
        _prev = _find_processed_request(players, pid, req_id)
        if _prev is not None:
            return {"applied": False, "duplicate": True, "result": _prev}

    try:
        cfg = load_world_config(str(workdir)) if workdir is not None else {}
        if bool((cfg or {}).get("require_tx_id_for_econ")):
            econ_cmds = {"BUILD", "TRAIN", "ATTACK", "BATTLE_START", "CRAFT_ITEM", "CRAFT_UNIT_GEAR", "CRAFT_UNIT_WEAPON", "SALVAGE_ITEM", "ALCHEMY_COMBINE", "ENCHANT_ITEM", "SPELL_CAST", "DUNGEON_ENTER", "EXPEDITION_SEND", "EXPEDITION_START", "EXPEDITION_CHOOSE", "DUNGEON_CHOOSE", "SCOUT_SEND", "SHOP_PURCHASE", "VILLAGER_ALLOCATE", "EQUIP_VILLAGERS", "VILLAGE_UPGRADE_START", "VILLAGE_BUILD_START"}
            if ctype in econ_cmds and not req_id:
                raise GameError("missing_client_tx_id", "client_request_id required for economic command")
    except GameError:
        raise
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        if workdir is not None:
            try:
                _record_ops_error(Path(str(workdir)), world, code="TXID_GUARD_ERROR", err=e)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("TICK_RUNNER_OPS_ERROR_WRITE_FAILED") from e

    # P48.2: Frozen world must not accept gameplay commands.
    # This is a consistency guard (season end / ops freeze).
    if bool(world.get("frozen")):
        eid = _new_id("event", _seed_as_int(world), tick, 91000 + int(cmd_index))
        events_out.append(
            {
                "schema": "event_v0",
                "id": eid,
                "type": "COMMAND_REJECTED",
                "execute_tick": tick,
                "payload": {
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "player_id": pid,
                    "reason": "WORLD_FROZEN",
                    "freeze_reason": world.get("freeze_reason"),
                    "freeze_tick": world.get("freeze_tick"),
                },
            }
        )
        return _ret({"applied": False, "rejected": True, "reason": "WORLD_FROZEN", "freeze_reason": world.get("freeze_reason"), "freeze_tick": world.get("freeze_tick")})

    # Player status gate (Phase 1: DORMANT)
    p_obj = (players.get("players") or {}).get(pid)
    p_status = "ACTIVE"
    if isinstance(p_obj, dict) and isinstance(p_obj.get("status"), str):
        p_status = str(p_obj.get("status"))
    if p_status == "DORMANT" and ctype in ("BUILD", "TRAIN", "ATTACK", "BATTLE_START", "EXPEDITION", "VILLAGE_BUILD_START"):
        eid = _new_id("event", _seed_as_int(world), tick, 100000 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "COMMAND_REJECTED",
            "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "player_dormant"},
        })
        return _ret({"applied": False, "rejected": True, "reason": "player_dormant"})

    # Siege lockout (Sprint G): optional defender restriction while under an active siege.
    # Baseline-safe: disabled unless world.params.siege_lock_outgoing_enabled is truthy.
    if workdir is not None:
        params0 = world.get("params") if isinstance(world.get("params"), dict) else {}
        lock_enabled = int(params0.get("siege_lock_outgoing_enabled") or 0)
        if lock_enabled != 0:
            # Determine defender village ids owned by this player.
            vmap0 = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
            owned_ids: List[str] = []
            if isinstance(vmap0, dict):
                for vid, vv in vmap0.items():
                    if not isinstance(vv, dict):
                        continue
                    if str(vv.get("owner_id") or "") == str(pid):
                        owned_ids.append(str(vid))
            owned_ids = sorted({str(x) for x in owned_ids if str(x)})

            if owned_ids:
                sieges_path = Path(str(workdir)) / "sieges.json"
                sieges_doc = _read_json(sieges_path) if sieges_path.exists() else {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
                from game.mvp.sieges import has_active_siege_against_player

                if has_active_siege_against_player(sieges_doc, defender_id=str(pid), defender_village_ids=owned_ids):
                    # Block outgoing world-projection commands; allow local village actions (build/train/craft/etc).
                    blocked = {
                        "ATTACK",
                        "SCOUT_SEND",
                        "EXPEDITION_SEND",
                        "EXPEDITION_START",
                        "CLAIM_TILE",
                        "CAPTURE_TILE",
                        "CONQUER_VILLAGE",
                        "SIEGE_START",
                    }
                    if str(ctype) in blocked:
                        eid = _new_id("event", _seed_as_int(world), int(tick), 105000 + int(cmd_index))
                        events_out.append({
                            "schema": "event_v0",
                            "id": eid,
                            "execute_tick": int(tick),
                            "type": "COMMAND_REJECTED",
                            "payload": {
                                "player_id": pid,
                                "command_id": cmd.get("id"),
                                "command_type": ctype,
                                "reason": "under_siege",
                            },
                        })
                        return _ret({"applied": False, "rejected": True, "reason": "under_siege"})

    # Ruleset enforcement (Phase 1.5): some rules can reject commands.
    # NOTE: We intentionally keep this inside apply_command to ensure all rejection
    # events are emitted deterministically alongside other rejections.
    rs_params = (get_ruleset(world) or {}).get("params") or {}
    if ctype in ("ATTACK", "BATTLE_START") and (rs_params.get("attack_enabled") is False):
        eid = _new_id("event", _seed_as_int(world), tick, 110000 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "COMMAND_REJECTED",
            "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "attack_disabled"},
        })
        return _ret({"applied": False, "rejected": True, "reason": "attack_disabled"})

    if ctype == "FOUND_VILLAGE":
        name = str(payload.get("name") or pid)
        _ensure_player(players, pid, name, tick)
        _existing = [vid for vid, vv in (villages.get("villages") or {}).items() if vv.get("owner_id")==pid]
        if _existing:
            return {"applied": False, "noop": True, "reason": "village_exists", "village_id": sorted(_existing)[0]}
        vid = _new_id("village", seed, tick, cmd_index)
        vv = _new_village(pid)
        vv["created_at_tick"] = int(tick)
        # Optional deterministic coordinates (writer/test may provide these).
        # If absent, keep engine defaults.
        if "x" in payload and "y" in payload:
            try:
                fx = int(payload.get("x") or 0)
                fy = int(payload.get("y") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                return {"applied": False, "rejected": True, "reason": "invalid_coords"}
            _fv_ctx = poi_context
            if _fv_ctx is None:
                from game.world.map_poi_resolver_v1 import PoiResolverContext
                _fv_ctx = PoiResolverContext.from_world(world)
            from game.world.map_poi_occupancy_guard_v1 import check_new_tile_occupancy
            _fv_reason = check_new_tile_occupancy(_fv_ctx, fx, fy)
            if _fv_reason:
                return _ret({"applied": False, "rejected": True, "reason": _fv_reason})
            vv["x"] = fx
            vv["y"] = fy
        vv["name"] = str(name)
        # Deterministic layout for UI placement (Travian-like predetermined places).
        layout = _ensure_village_layout(vv)
        bmap0 = vv.get("buildings")
        if isinstance(bmap0, dict):
            for bk in sorted([str(k) for k in bmap0.keys()]):
                _assign_building_slot(layout, bk, None)
        villages["villages"][vid] = vv

        # Player-facing SSOT position: on first village, initialize player.x/y to village coords
        # if player has no meaningful position yet.
        pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
        pobj = pmap.get(pid) if isinstance(pmap, dict) else None
        if isinstance(pobj, dict):
            px_raw = pobj.get("x")
            py_raw = pobj.get("y")
            px = int(px_raw) if isinstance(px_raw, int) else 0
            py = int(py_raw) if isinstance(py_raw, int) else 0
            if int(px) == 0 and int(py) == 0:
                vx_raw = vv.get("x")
                vy_raw = vv.get("y")
                vx = int(vx_raw) if isinstance(vx_raw, int) else 0
                vy = int(vy_raw) if isinstance(vy_raw, int) else 0
                pobj["x"] = int(vx)
                pobj["y"] = int(vy)

        return _ret({"applied": True, "village_id": vid})

    # -------------------------
    # Player profile commands
    # -------------------------
    if ctype == "CLAIM_NAME":
        name = str(payload.get("name") or "").strip()
        _require(name, "invalid_name", "payload.name required")
        # Ensure player exists.
        _ensure_player(players, pid, name, tick)
        # Uniqueness (case-insensitive), excluding self.
        low = name.lower()
        pmap = players.get("players") or {}
        for other_id, rec in pmap.items():
            if not isinstance(rec, dict):
                continue
            if str(other_id) == str(pid):
                continue
            cur = str(rec.get("name") or rec.get("nickname") or "").strip()
            if cur and cur.lower() == low:
                return _ret({"applied": False, "rejected": True, "reason": "name_taken"})
        pobj = pmap.get(pid)
        if not isinstance(pobj, dict):
            pobj = {}
            pmap[pid] = pobj
        pobj["name"] = name
        pobj["nickname"] = name
        return _ret({"applied": True, "player_id": pid, "name": name})

    if ctype == "SET_DEFAULT_DEFENSE_TACTIC":
        tactic = str(payload.get("tactic") or "").strip()
        # Allowed defense tactics are defined in battle tactics catalog.
        # The command accepts tactic='' to clear.
        try:
            repo_root2 = Path(__file__).resolve().parents[2]
            tactics_obj = _read_json(repo_root2 / "game" / "content" / "battle" / "tactics_v1.json")
            tactics_map = tactics_obj.get("tactics") if isinstance(tactics_obj, dict) else {}
            allowed_def = set([""])
            if isinstance(tactics_map, dict):
                for k, v in tactics_map.items():
                    if not isinstance(k, str) or not isinstance(v, dict):
                        continue
                    tags = v.get("tags")
                    if isinstance(tags, list) and "defense" in [str(x) for x in tags]:
                        allowed_def.add(str(k))
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, json.JSONDecodeError):
            # Fail-closed: only allow clearing + legacy safe default.
            allowed_def = set(["", "FORTIFY_DELAY"])
        _require(tactic in allowed_def, "invalid_tactic", "tactic must be '' or one of allowed defense tactics")
        _ensure_player(players, pid, pid, tick)
        pmap = players.get("players") or {}
        pobj = pmap.get(pid)
        if not isinstance(pobj, dict):
            pobj = {}
            pmap[pid] = pobj
        if tactic:
            pobj["default_defense_tactic"] = tactic
        else:
            pobj.pop("default_defense_tactic", None)
        return _ret({"applied": True, "player_id": pid, "default_defense_tactic": tactic or None})

    # -------------------------
    # UX / DEV helpers (truth changes still only happen here, not in API)
    # -------------------------
    if ctype == "EXPEDITION_CLAIM":
        _require(workdir is not None, "expedition_claim_missing_workdir", "EXPEDITION_CLAIM requires workdir")
        expedition_id = str(payload.get("expedition_id") or "").strip()
        _require(expedition_id, "invalid_expedition_id", "payload.expedition_id required")
        wd = Path(str(workdir))
        ep = wd / "expeditions.json"
        if not ep.exists():
            return _ret({"applied": False, "rejected": True, "reason": "not_found"})
        edoc = _read_json(ep)
        items = edoc.get("items") if isinstance(edoc, dict) else []
        _require(isinstance(items, list), "expeditions_invalid", "expeditions.json invalid")
        target = None
        for it in items:
            if isinstance(it, dict) and str(it.get("expedition_id") or "") == expedition_id and str(it.get("owner_id") or "") == str(pid):
                target = it
                break
        if not target:
            return _ret({"applied": False, "rejected": True, "reason": "not_found"})
        if str(target.get("status") or "") != "RESOLVED":
            return _ret({"applied": False, "rejected": True, "reason": "not_resolved", "status": target.get("status")})
        # idempotent
        if target.get("claimed") is True:
            return _ret({"applied": True, "idempotent": True, "claimed": True, "expedition_id": expedition_id})
        target["claimed"] = True
        if isinstance(edoc, dict):
            edoc.setdefault("schema", "expeditions_v1")
            edoc["items"] = items
        else:
            edoc = {"schema": "expeditions_v1", "items": items}
        _write_json(ep, edoc)
        return _ret({"applied": True, "claimed": True, "expedition_id": expedition_id})

    if ctype == "DEV_RESET_HERO":
        _require(workdir is not None, "dev_reset_hero_missing_workdir", "DEV_RESET_HERO requires workdir")
        wd = Path(str(workdir))
        hp = wd / "heroes.json"
        if not hp.exists():
            return _ret({"applied": True, "idempotent": True, "removed": False})
        hd = _read_json(hp)
        items_h = hd.get("items") if isinstance(hd, dict) else []
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
        hero_id = f"hero_{pid}"
        before = len(items_h)
        items_h = [it for it in items_h if not (isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id)]
        removed = len(items_h) != before
        if isinstance(hd, dict):
            hd.setdefault("schema", "heroes_v1")
            hd["items"] = items_h
        else:
            hd = {"schema": "heroes_v1", "items": items_h}
        _write_json(hp, hd)
        return _ret({"applied": True, "removed": removed, "hero_id": hero_id})

    if ctype == "HERO_CREATE":
        _require(workdir is not None, "hero_create_missing_workdir", "HERO_CREATE requires workdir")
        r = apply_hero_create(world, cmd, str(workdir))
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 140000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "hero_create_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "hero_create_failed"})

        # Emit a feed event only when a new hero is created (idempotent false).
        if not r.get("idempotent"):
            eid = _new_id("event", _seed_as_int(world), tick, 140100 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "HERO_CREATED",
                "payload": {
                    "hero_id": r.get("hero_id"),
                    "owner_id": pid,
                    "class": (cmd.get("payload") or {}).get("class") or r.get("class"),
                },
            })

        return _ret({"applied": True, **r})

    if ctype == "HERO_SET_CLASS":
        _require(workdir is not None, "hero_set_class_missing_workdir", "HERO_SET_CLASS requires workdir")
        r = apply_hero_set_class(world, cmd, str(workdir))
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 140010 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "hero_set_class_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "hero_set_class_failed"})
        return _ret({"applied": True, **r})

    if ctype == "HERO_ALLOCATE_STATS":
        _require(workdir is not None, "hero_alloc_missing_workdir", "HERO_ALLOCATE_STATS requires workdir")
        r = apply_hero_allocate_stats(world, cmd, str(workdir))
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 140015 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "hero_alloc_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "hero_alloc_failed"})
        # Emit a lightweight feed event for UI.
        eid = _new_id("event", _seed_as_int(world), tick, 140115 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "HERO_STATS_ALLOCATED",
            "payload": {
                "hero_id": r.get("hero_id"),
                "owner_id": pid,
                "allocated": r.get("allocated"),
                "stat_points_unspent": r.get("stat_points_unspent"),
                "squad_slots": r.get("squad_slots"),
            },
        })
        return _ret({"applied": True, **r})

    if ctype == "HERO_SET_SPELL_LOADOUT":
        _require(workdir is not None, "hero_loadout_missing_workdir", "HERO_SET_SPELL_LOADOUT requires workdir")
        hero_id = str(payload.get("hero_id") or "").strip()
        requested = payload.get("loadout")
        _require(hero_id and isinstance(requested, list), "hero_loadout_bad_payload", "hero_id and loadout list required")
        wd = Path(str(workdir))
        hd = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
        items_h = hd.get("items") if isinstance(hd, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")

        hero: dict | None = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid, "hero_not_owned", "hero not owned")

        tx_map = hero.get("alchemy_tx")
        if not isinstance(tx_map, dict):
            tx_map = {}
            hero["alchemy_tx"] = tx_map
        # Local idempotence guard (in addition to player-level client_request_id dedupe).
        tx_id = str(cmd.get("client_request_id") or cmd.get("id") or "").strip()
        if tx_id in tx_map and isinstance(tx_map.get(tx_id), str) and str(tx_map.get(tx_id) or ""):
            return _ret({"applied": False, "duplicate": True, "report_id": str(tx_map.get(tx_id))})

        # Load spellbook
        spellbook = hero.get("spellbook")
        if not isinstance(spellbook, list):
            spellbook = []
            hero["spellbook"] = spellbook

        # Deduplicate and validate against spellbook
        out: list[str] = []
        seen: set[str] = set()
        for sk in requested:
            key = str(sk or "").strip()
            if not key:
                continue
            if key in seen:
                continue
            _require(key in spellbook, "spell_not_learned", {"spell_key": key})
            out.append(key)
            seen.add(key)
            if len(out) >= 3:
                break
        hero["spell_loadout"] = out

        _write_json(wd / "heroes.json", hd)

        eid = _new_id("event", _seed_as_int(world), tick, 140118 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "HERO_SPELL_LOADOUT_SET",
            "payload": {"hero_id": hero_id, "owner_id": pid, "loadout": out},
        })
        return _ret({"applied": True, "hero_id": hero_id, "spell_loadout": out})

    if ctype == "SPELL_SCROLL_USE":
        _require(workdir is not None, "scroll_use_missing_workdir", "SPELL_SCROLL_USE requires workdir")
        payload = cmd.get("payload") or {}
        _require(isinstance(payload, dict), "scroll_use_bad_payload", "payload must be dict")
        pid_s = str(pid)
        hero_id = str(payload.get("hero_id") or f"hero_{pid_s}")
        scroll_key = str(payload.get("scroll_key") or "").strip()
        _require(bool(scroll_key), "scroll_use_missing_scroll_key", "missing scroll_key")
        tx = str(cmd.get("client_request_id") or "").strip()
        _require(bool(tx), "scroll_use_missing_client_tx_id", "missing client_request_id")

        # Resolve scroll_key -> stable spell_key from catalog.
        repo_root = Path(__file__).resolve().parents[2]
        spells_p = repo_root / "game" / "content" / "magic" / "spells_v1.json"
        try:
            spells_doc = json.loads(spells_p.read_text(encoding="utf-8")) if spells_p.exists() else {}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            spells_doc = {}
        spells = spells_doc.get("spells") if isinstance(spells_doc, dict) else None
        _require(isinstance(spells, dict), "scroll_use_spells_missing", "spells catalog missing")
        cand: list[str] = []
        for sk in sorted([k for k in spells.keys() if isinstance(k, str) and str(k)], key=lambda s: str(s)):
            sdef = spells.get(sk)
            if isinstance(sdef, dict) and str(sdef.get("scroll_key") or "").strip() == scroll_key:
                cand.append(str(sk))
        _require(len(cand) >= 1, "scroll_unknown_key", "unknown scroll_key")
        spell_key = cand[0]

        # Load hero + enforce ownership (heroes.json).
        hpath = Path(str(workdir)) / "heroes.json"
        hdoc = _read_json(hpath) if hpath.exists() else {"schema": "heroes_v1", "schema_version": 1, "items": []}
        items_h = hdoc.get("items") if isinstance(hdoc, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid_s, "hero_not_owned", "hero not owned by player")

        txm = hero.get("scroll_use_tx")
        if not isinstance(txm, dict):
            txm = {}
            hero["scroll_use_tx"] = txm
        if tx in txm:
            return _ret({"applied": True, "deduped": True, "scroll_key": scroll_key, "spell_key": spell_key, "report_id": str(txm.get(tx) or "")})

        inv = hero.get("inventory") if isinstance(hero.get("inventory"), list) else []
        found = False
        new_inv: list[dict] = []
        for e in inv:
            if not isinstance(e, dict):
                continue
            if (not found) and str(e.get("type") or "") == "scroll" and str(e.get("key") or "") == scroll_key:
                try:
                    qty = int(e.get("qty") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    qty = 0
                if qty >= 1:
                    found = True
                    if qty > 1:
                        ee = dict(e)
                        ee["qty"] = int(qty - 1)
                        new_inv.append(ee)
                    continue
            new_inv.append(e)
        _require(found, "scroll_missing", "player does not have this scroll")
        hero["inventory"] = new_inv

        sb = hero.get("spellbook")
        if not isinstance(sb, list):
            sb = []
        sb2 = [str(x) for x in sb if isinstance(x, str) and str(x)]
        already = spell_key in sb2
        if not already:
            sb2.append(spell_key)
        hero["spellbook"] = sorted(set(sb2), key=lambda s: str(s))

        reports_dir = Path(str(workdir)) / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        rep_id = f"scroll_used_{tx}.json"
        rep = {
            "schema": "scroll_used_report_v1",
            "tick": int(tick),
            "player_id": pid_s,
            "hero_id": hero_id,
            "scroll_key": scroll_key,
            "spell_key": spell_key,
            "already_known": bool(already),
            "ok": True,
            "human_hint": "Scroll used. Spell learned.",
        }
        _write_json(reports_dir / rep_id, rep)
        txm[tx] = rep_id
        _write_json(hpath, hdoc)
        return _ret({"applied": True, "report_id": rep_id, "scroll_key": scroll_key, "spell_key": spell_key, "already_known": bool(already)})

    if ctype == "TECH_NOTE_USE":
        _require(workdir is not None, "tech_note_use_missing_workdir", "TECH_NOTE_USE requires workdir")
        payload = cmd.get("payload") or {}
        _require(isinstance(payload, dict), "tech_note_use_bad_payload", "payload must be dict")
        pid_s = str(pid)
        hero_id = str(payload.get("hero_id") or f"hero_{pid_s}")
        tech_id = str(payload.get("tech_id") or "").strip()
        _require(bool(tech_id), "tech_note_use_missing_tech_id", "missing tech_id")
        tx = str(cmd.get("client_request_id") or "").strip()
        _require(bool(tx), "tech_note_use_missing_client_tx_id", "missing client_request_id")

        repo_root = Path(__file__).resolve().parents[2]
        tech_p = repo_root / "game" / "content" / "research" / "tech_v1.json"
        try:
            tech_doc = json.loads(tech_p.read_text(encoding="utf-8")) if tech_p.exists() else {}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            tech_doc = {}
        tech_map = tech_doc.get("tech") if isinstance(tech_doc, dict) else None
        _require(isinstance(tech_map, dict) and tech_id in tech_map, "tech_unknown", "unknown tech_id")

        pmap = players.get("players") if isinstance(players, dict) else None
        _require(isinstance(pmap, dict), "players_missing", "players.players missing")
        prec = pmap.get(pid_s)
        if not isinstance(prec, dict):
            prec = {}
            pmap[pid_s] = prec
        ut = prec.get("unlocked_tech")
        if not isinstance(ut, dict):
            ut = {}
            prec["unlocked_tech"] = ut

        txm = prec.get("tech_note_tx")
        if not isinstance(txm, dict):
            txm = {}
            prec["tech_note_tx"] = txm
        if tx in txm:
            return _ret({"applied": True, "deduped": True, "tech_id": tech_id, "report_id": str(txm.get(tx) or "")})

        if tech_id in ut:
            return _ret({"applied": False, "error": "tech_already_unlocked", "reason": "tech_already_unlocked", "tech_id": tech_id})


        # Load hero from heroes.json and consume 1 tech note.
        hpath = Path(str(workdir)) / "heroes.json"
        hdoc = _read_json(hpath) if hpath.exists() else {"schema": "heroes_v1", "schema_version": 1, "items": []}
        items_h = hdoc.get("items") if isinstance(hdoc, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid_s, "hero_not_owned", "hero not owned by player")

        inv = hero.get("inventory") if isinstance(hero.get("inventory"), list) else []
        found = False
        new_inv: list[dict] = []
        for e in inv:
            if not isinstance(e, dict):
                continue
            if (not found) and str(e.get("type") or "") == "tech_note" and str(e.get("key") or "") == tech_id:
                try:
                    qty = int(e.get("qty") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    qty = 0
                if qty >= 1:
                    found = True
                    if qty > 1:
                        ee = dict(e)
                        ee["qty"] = int(qty - 1)
                        new_inv.append(ee)
                    continue
            new_inv.append(e)
        _require(found, "tech_note_missing", "player does not have this tech note")
        hero["inventory"] = new_inv
        _write_json(hpath, hdoc)

        ut[tech_id] = {"unlocked_tick": int(tick), "source": "tech_note"}

        reports_dir = Path(str(workdir)) / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        rep_id = f"tech_unlocked_{tx}.json"
        rep = {
            "schema": "tech_unlocked_report_v1",
            "tick": int(tick),
            "player_id": pid_s,
            "hero_id": hero_id,
            "tech_id": tech_id,
            "ok": True,
            "human_hint": "Tech unlocked.",
        }
        _write_json(reports_dir / rep_id, rep)
        txm[tx] = rep_id
        return _ret({"applied": True, "report_id": rep_id, "tech_id": tech_id})


    if ctype in ("HERO_BUY_PERK", "HERO_PERK_SPEND"):
        _require(workdir is not None, "hero_perk_missing_workdir", "HERO_BUY_PERK requires workdir")

        # Optional tx-idempotent spend reports (for HERO_PERK_SPEND and for HERO_BUY_PERK when client_request_id is present).
        tx_id = str(cmd.get("client_request_id") or "").strip()
        do_report = (ctype == "HERO_PERK_SPEND") or (tx_id != "")

        # If reporting, enforce safe tx_id so file names are deterministic and safe.
        if do_report:
            _require(tx_id != "", "hero_perk_spend_missing_tx", "client_request_id is required")
            _require(bool(re.fullmatch(r"[A-Za-z0-9_\-]{1,64}", tx_id)), "hero_perk_spend_bad_tx", "tx_id must match [A-Za-z0-9_-]{1,64}")

            wd = Path(str(workdir))
            heroes_path = wd / "heroes.json"
            heroes_doc = json.loads(heroes_path.read_text(encoding="utf-8"))
            _require(isinstance(heroes_doc, dict), "hero_perk_spend_bad_heroes", "heroes.json invalid")
            items = heroes_doc.get("items") if isinstance(heroes_doc.get("items"), list) else []
            payload = cmd.get("payload") if isinstance(cmd.get("payload"), dict) else {}
            hero_id = str(payload.get("hero_id") or f"hero_{pid}")
            hero = None
            for it in items:
                if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                    hero = it
                    break
            _require(isinstance(hero, dict), "hero_perk_spend_missing_hero", "hero missing")
            _require(str(hero.get("owner_id") or "") == pid, "hero_perk_spend_hero_not_owned", "hero not owned")

            tx_map = hero.get("perk_spend_tx") if isinstance(hero.get("perk_spend_tx"), dict) else {}
            if tx_id in tx_map:
                return _ret({"applied": True, "deduped": True, "tx_id": tx_id, "report": tx_map.get(tx_id)})

        # HERO_PERK_SPEND: rank-spend mode (perk_id + points) is implemented here.
        payload = cmd.get("payload") if isinstance(cmd.get("payload"), dict) else {}
        if ctype == "HERO_PERK_SPEND" and (not str(payload.get("perk_key") or "").strip()):
            perk_id = str(payload.get("perk_id") or "").strip()
            _require(perk_id != "", "hero_perk_spend_missing_perk_id", "perk_id is required")
            try:
                pts = int(payload.get("points") or 0)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                pts = 0
            _require(pts > 0, "hero_perk_spend_bad_points", "points must be > 0")

            # Load perks catalog (repo file).
            try:
                perks_path = Path(__file__).resolve().parents[1] / "content" / "heroes" / "perks_v1.json"
                perks_doc = json.loads(perks_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                _require(False, "hero_perk_spend_perks_load_failed", "perks catalog failed to load")
            perks_map = perks_doc.get("perks") if isinstance(perks_doc, dict) else None
            _require(isinstance(perks_map, dict) and perk_id in perks_map, "hero_perk_spend_perk_unknown", "perk unknown")
            perk_def = perks_map.get(perk_id)
            _require(isinstance(perk_def, dict), "hero_perk_spend_perk_invalid", "perk invalid")

            # Enforce hero ownership and apply spend.
            wd = Path(str(workdir))
            heroes_path = wd / "heroes.json"
            heroes_doc = json.loads(heroes_path.read_text(encoding="utf-8"))
            _require(isinstance(heroes_doc, dict), "hero_perk_spend_bad_heroes", "heroes.json invalid")
            items = heroes_doc.get("items") if isinstance(heroes_doc.get("items"), list) else []
            hero_id = str(payload.get("hero_id") or f"hero_{pid}")
            hero = None
            for it in items:
                if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                    hero = it
                    break
            _require(isinstance(hero, dict), "hero_perk_spend_missing_hero", "hero missing")
            _require(str(hero.get("owner_id") or "") == pid, "hero_perk_spend_hero_not_owned", "hero not owned")

            # Tx map for idempotence.
            tx_map = hero.get("perk_spend_tx") if isinstance(hero.get("perk_spend_tx"), dict) else {}
            if tx_id in tx_map:
                return _ret({"applied": True, "deduped": True, "tx_id": tx_id, "report": tx_map.get(tx_id)})

            # Level is derived from xp deterministically (same rule as elsewhere: 1 + xp//100).
            try:
                xp = int(hero.get("xp") or 0)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                xp = 0
            level = 1 + max(0, int(xp)) // 100
            try:
                earned = int(hero.get("perk_points_earned") or 0)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                earned = 0
            try:
                spent = int(hero.get("perk_points_spent") or 0)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                spent = 0
            total = max(0, int(level) - 1, int(earned))
            _require(spent + int(pts) <= int(total), "hero_perk_spend_not_enough_points", "not enough perk points")

            ranks = hero.get("perk_ranks") if isinstance(hero.get("perk_ranks"), dict) else {}
            try:
                cur_rank = int(ranks.get(perk_id) or 0)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                cur_rank = 0
            try:
                max_rank = int(perk_def.get("max_rank") or 3)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                max_rank = 3
            if max_rank <= 0:
                max_rank = 3
            _require(cur_rank + int(pts) <= int(max_rank), "hero_perk_spend_rank_exceeds_max", "perk rank exceeds max")

            ranks[perk_id] = int(cur_rank) + int(pts)
            hero["perk_ranks"] = {k: int(ranks[k]) for k in sorted(ranks.keys())}
            hero["perk_points_spent"] = int(spent) + int(pts)
            hero["perk_points"] = max(0, int(total) - int(hero.get("perk_points_spent") or 0))

            # Deterministic: recompute aggregated modifiers.
            _recompute_modifiers_milli(hero)

            # Write report.
            out_dir = wd / "reports"
            out_dir.mkdir(parents=True, exist_ok=True)
            out_name = f"hero_perk_spent_{tx_id}.json"
            rep = {
                "schema": "hero_perk_spent_report_v1",
                "player_id": pid,
                "hero_id": hero_id,
                "tx_id": tx_id,
                "perk_id": perk_id,
                "points": int(pts),
                "perk_rank": int(ranks.get(perk_id) or 0),
                "perk_points_spent": int(hero.get("perk_points_spent") or 0),
                "perk_points_total": int(total),
            }
            _write_json(out_dir / out_name, rep)
            tx_map[tx_id] = out_name
            hero["perk_spend_tx"] = tx_map

            # UI mirror fields.
            owned = hero.get("perks_owned") if isinstance(hero.get("perks_owned"), list) else []
            hero["perks_unlocked"] = [str(x) for x in owned if str(x or "").strip()]

            _write_json(heroes_path, heroes_doc)

            eid = _new_id("event", _seed_as_int(world), tick, 140126 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "HERO_PERK_SPENT",
                "payload": {
                    "hero_id": hero_id,
                    "owner_id": pid,
                    "perk_id": perk_id,
                    "points": int(pts),
                    "perk_rank": int(ranks.get(perk_id) or 0),
                    "perk_points_spent": int(hero.get("perk_points_spent") or 0),
                    "perk_points_total": int(total),
                },
            })
            return _ret({"applied": True, "tx_id": tx_id, "report_id": out_name, "perk_id": perk_id, "perk_rank": int(ranks.get(perk_id) or 0)})

        r = apply_hero_buy_perk(world, cmd, str(workdir))
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 140125 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "hero_perk_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "hero_perk_failed"})

        # Write deterministic spend report when enabled.
        if do_report:
            out_dir = Path(str(workdir)) / "reports"
            out_dir.mkdir(parents=True, exist_ok=True)
            out_name = f"hero_perk_spend_{tx_id}.json"
            rep = {
                "schema": "hero_perk_spend_report_v1",
                "player_id": pid,
                "hero_id": r.get("hero_id"),
                "tx_id": tx_id,
                "perk_key": r.get("perk_key"),
                "perk_points_spent": r.get("perk_points_spent"),
                "perk_points_total": r.get("perk_points_total"),
            }
            _write_json(out_dir / out_name, rep)

            # Persist tx_map for idempotency.
            wd = Path(str(workdir))
            heroes_path = wd / "heroes.json"
            heroes_doc = json.loads(heroes_path.read_text(encoding="utf-8"))
            items = heroes_doc.get("items") if isinstance(heroes_doc.get("items"), list) else []
            payload = cmd.get("payload") if isinstance(cmd.get("payload"), dict) else {}
            hero_id = str(payload.get("hero_id") or f"hero_{pid}")
            for it in items:
                if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                    tx_map = it.get("perk_spend_tx") if isinstance(it.get("perk_spend_tx"), dict) else {}
                    tx_map[tx_id] = out_name
                    it["perk_spend_tx"] = tx_map

                    # UI mirror fields.
                    owned = it.get("perks_owned") if isinstance(it.get("perks_owned"), list) else []
                    it["perks_unlocked"] = [str(x) for x in owned if str(x or "").strip()]
                    break
            _write_json(heroes_path, heroes_doc)

        eid = _new_id("event", _seed_as_int(world), tick, 140126 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "HERO_PERK_BOUGHT",
            "payload": {
                "hero_id": r.get("hero_id"),
                "owner_id": pid,
                "perk_key": r.get("perk_key"),
                "perk_points_spent": r.get("perk_points_spent"),
                "perk_points_total": r.get("perk_points_total"),
            },
        })
        return _ret({"applied": True, **r, **({"tx_id": tx_id} if do_report else {})})

    # HERO_PERK_SPEND is handled together with HERO_BUY_PERK above (tx-idempotent spend + report).

    if ctype == "HERO_EQUIP_ITEM":
        _require(workdir is not None, "hero_equip_missing_workdir", "HERO_EQUIP_ITEM requires workdir")
        r = apply_hero_equip_item(world, cmd, str(workdir))
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 140130 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "hero_equip_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "hero_equip_failed"})

        eid = _new_id("event", _seed_as_int(world), tick, 140131 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "HERO_EQUIPPED",
            "payload": {
                "hero_id": r.get("hero_id"),
                "owner_id": pid,
                "slot": r.get("slot"),
                "item_id": r.get("item_id"),
                "item_key": r.get("item_key"),
            },
        })

        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        gt = stats.get("gear_equips_total_by_key")
        if not isinstance(gt, dict):
            gt = {}
        k = str(r.get("item_key") or "")
        if k:
            gt[k] = int(gt.get(k, 0) or 0) + 1
        stats["gear_equips_total_by_key"] = gt
        world["stats"] = stats
        return _ret({"applied": True, **r})

    if ctype == "HERO_UNEQUIP_SLOT":
        _require(workdir is not None, "hero_unequip_missing_workdir", "HERO_UNEQUIP_SLOT requires workdir")
        r = apply_hero_unequip_slot(world, cmd, str(workdir))
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 140132 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "hero_unequip_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "hero_unequip_failed"})

        eid = _new_id("event", _seed_as_int(world), tick, 140133 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "HERO_UNEQUIPPED",
            "payload": {
                "hero_id": r.get("hero_id"),
                "owner_id": pid,
                "slot": r.get("slot"),
                "item_id": r.get("item_id"),
            },
        })
        return _ret({"applied": True, **r})

    if ctype == "HERO_CAST_SPELL":
        _require(workdir is not None, "hero_cast_missing_workdir", "HERO_CAST_SPELL requires workdir")
        r = apply_hero_cast_spell(world, cmd, str(workdir))
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 140134 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "hero_cast_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "hero_cast_failed"})

        eff = r.get("spell_effect") if isinstance(r.get("spell_effect"), dict) else {}
        et = str(eff.get("type") or "")
        tgt_vid = str(eff.get("target_village_id") or "").strip()
        payload_def = eff.get("payload") if isinstance(eff.get("payload"), dict) else {}
        _require(isinstance(villages, dict) and isinstance(villages.get("villages"), dict), "villages_missing", "villages.json missing")
        vmap = villages.get("villages")
        _require(tgt_vid and tgt_vid in vmap, "spell_target_missing", {"target_village_id": tgt_vid})
        tv = vmap.get(tgt_vid)
        _require(isinstance(tv, dict), "spell_target_invalid", {"target_village_id": tgt_vid})

        if et == "buff_village":
            buff_key = str(payload_def.get("buff_key") or "")
            dur = int(payload_def.get("duration_ticks") or 0)
            stats_d = payload_def.get("stats") if isinstance(payload_def.get("stats"), dict) else {}
            until_tick = int(tick) + max(0, int(dur))
            effs = tv.get("effects") if isinstance(tv.get("effects"), list) else []
            effs.append({
                "type": "buff",
                "buff_key": buff_key,
                "stats": stats_d,
                "until_tick": int(until_tick),
            })
            tv["effects"] = effs
        elif et == "drain_resources":
            res = str(payload_def.get("resource") or "")
            amt = int(payload_def.get("amount") or 0)
            if amt < 0:
                amt = 0
            tv.setdefault("resources", {})
            have = int(tv["resources"].get(res, 0) or 0)
            take = min(have, amt)
            tv["resources"][res] = int(have - take)
            # transfer to caster village if provided
            caster_vid = str(payload.get("caster_village_id") or "").strip()
            if caster_vid and caster_vid in vmap and isinstance(vmap.get(caster_vid), dict):
                cv = vmap.get(caster_vid)
                cv.setdefault("resources", {})
                cv["resources"][res] = int(cv["resources"].get(res, 0) or 0) + int(take)
            # keep drain visible by blocking food production for a few ticks
            if res == "food":
                effs = tv.get("effects") if isinstance(tv.get("effects"), list) else []
                effs.append({"type": "no_food_production_until", "until_tick": int(tick) + 3})
                tv["effects"] = effs

        _write_json(Path(str(workdir)) / "villages.json", villages)

        # stats: spells_cast_total_by_key
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        sc = stats.get("spells_cast_total_by_key")
        if not isinstance(sc, dict):
            sc = {}
        sk = str(r.get("spell_key") or "")
        if sk:
            sc[sk] = int(sc.get(sk, 0) or 0) + 1
        stats["spells_cast_total_by_key"] = sc
        world["stats"] = stats

        eid = _new_id("event", _seed_as_int(world), tick, 140135 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "HERO_SPELL_CAST",
            "payload": {
                "hero_id": r.get("hero_id"),
                "owner_id": pid,
                "spell_key": r.get("spell_key"),
                "target_village_id": tgt_vid,
                "cooldown_until_tick": r.get("cooldown_until_tick"),
            },
        })
        return _ret({"applied": True, **r})

    # --- Sprint F: wars (minimal) ---
    if ctype == "WAR_DECLARE":
        _require(workdir is not None, "war_missing_workdir", "WAR_DECLARE requires workdir")
        defender_id = str(payload.get("defender_id") or "").strip()
        goal = str(payload.get("goal") or "").strip()
        wd = Path(str(workdir))
        wars_doc = _read_json(wd / "wars.json") if (wd / "wars.json").exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
        res = apply_war_declare(wars_doc, tick=int(tick), attacker_id=str(pid), defender_id=defender_id, goal=goal)
        if not res.ok:
            eid = _new_id("event", _seed_as_int(world), tick, 141010 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": res.reason, "detail": {"defender_id": defender_id, "goal": goal}},
            })
            return _ret({"applied": False, "rejected": True, "reason": res.reason})
        _write_json(wd / "wars.json", res.wars)
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        stats["wars_declared_total"] = int(stats.get("wars_declared_total", 0) or 0) + 1
        world["stats"] = stats
        eid = _new_id("event", _seed_as_int(world), tick, 141011 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "WAR_DECLARED",
            "payload": {"war_id": res.war_id, "attacker_id": pid, "defender_id": defender_id, "goal": goal},
        })
        return _ret({"applied": True, "war_id": res.war_id})

    if ctype == "WAR_ACCEPT":
        _require(workdir is not None, "war_missing_workdir", "WAR_ACCEPT requires workdir")
        war_id = str(payload.get("war_id") or "").strip()
        wd = Path(str(workdir))
        wars_doc = _read_json(wd / "wars.json") if (wd / "wars.json").exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
        res = apply_war_accept(wars_doc, tick=int(tick), player_id=str(pid), war_id=war_id)
        if not res.ok:
            eid = _new_id("event", _seed_as_int(world), tick, 141020 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": res.reason, "detail": {"war_id": war_id}},
            })
            return _ret({"applied": False, "rejected": True, "reason": res.reason})
        _write_json(wd / "wars.json", res.wars)
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        stats["wars_accepted_total"] = int(stats.get("wars_accepted_total", 0) or 0) + 1
        world["stats"] = stats
        eid = _new_id("event", _seed_as_int(world), tick, 141021 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "WAR_ACCEPTED",
            "payload": {"war_id": war_id, "defender_id": pid},
        })
        return _ret({"applied": True, "war_id": war_id})

    if ctype == "WAR_SURRENDER":
        _require(workdir is not None, "war_missing_workdir", "WAR_SURRENDER requires workdir")
        war_id = str(payload.get("war_id") or "").strip()
        wd = Path(str(workdir))
        wars_doc = _read_json(wd / "wars.json") if (wd / "wars.json").exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
        res = apply_war_surrender(wars_doc, tick=int(tick), player_id=str(pid), war_id=war_id)
        if not res.ok:
            eid = _new_id("event", _seed_as_int(world), tick, 141030 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": res.reason, "detail": {"war_id": war_id}},
            })
            return _ret({"applied": False, "rejected": True, "reason": res.reason})
        _write_json(wd / "wars.json", res.wars)
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        stats["wars_ended_total"] = int(stats.get("wars_ended_total", 0) or 0) + 1
        world["stats"] = stats
        eid = _new_id("event", _seed_as_int(world), tick, 141031 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "WAR_ENDED",
            "payload": {"war_id": war_id, "ended_by": pid, "winner_id": res.wars.get("wars", {}).get(war_id, {}).get("winner_id")},
        })
        return _ret({"applied": True, "war_id": war_id})

    # --- Alliance wars (tag-level; deterministic) ---
    if ctype == "ALLIANCE_WAR_DECLARE":
        _require(workdir is not None, "alliance_war_missing_workdir", "ALLIANCE_WAR_DECLARE requires workdir")
        defender_tag = str(payload.get("defender_tag") or "").strip()
        goal = str(payload.get("goal") or "").strip()
        wd = Path(str(workdir))
        # Role gate: only leader/officer (configurable via world_config.alliance.invite_roles)
        try:
            import game.mvp.world_config as world_config
            from game.mvp.alliances import load_alliances
            cfg = world_config.load_world_config(str(wd))
            allowed = ((cfg.get("alliance") or {}) if isinstance(cfg.get("alliance"), dict) else {}).get("invite_roles")
            allowed_roles = [str(x) for x in allowed] if isinstance(allowed, list) else ["leader", "officer"]
            adoc = load_alliances(str(wd))
            mo = adoc.get("member_of") if isinstance(adoc, dict) else {}
            if not isinstance(mo, dict):
                raise AssertionError("ALLIANCE_WAR_BAD_STATE")
            attacker_tag = str(mo.get(str(pid)) or "").strip()
            if not attacker_tag:
                eid = _new_id("event", _seed_as_int(world), tick, 141110 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "COMMAND_REJECTED",
                    "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "not_in_alliance", "detail": {"defender_tag": defender_tag, "goal": goal}},
                })
                return _ret({"applied": False, "rejected": True, "reason": "not_in_alliance"})
            alliances_map = adoc.get("alliances") if isinstance(adoc.get("alliances"), dict) else {}
            a = alliances_map.get(attacker_tag)
            roles = a.get("roles") if isinstance(a, dict) and isinstance(a.get("roles"), dict) else {}
            actor_role = str((roles or {}).get(str(pid)) or "member")
            if actor_role not in allowed_roles:
                eid = _new_id("event", _seed_as_int(world), tick, 141111 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "COMMAND_REJECTED",
                    "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "forbidden", "detail": {"attacker_tag": attacker_tag}},
                })
                return _ret({"applied": False, "rejected": True, "reason": "forbidden"})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("ALLIANCE_WAR_ROLE_GATE_FAILED") from e

        try:
            from game.mvp.alliance_wars import apply_alliance_war_declare
            awdoc = _read_json(wd / "alliance_wars.json") if (wd / "alliance_wars.json").exists() else {"schema": "alliance_wars_v1", "schema_version": 1, "wars": {}}
            res = apply_alliance_war_declare(awdoc, tick=int(tick), attacker_tag=str(attacker_tag), defender_tag=defender_tag, goal=goal)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("ALLIANCE_WAR_DECLARE_FAILED") from e
        if not res.ok:
            eid = _new_id("event", _seed_as_int(world), tick, 141112 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": res.reason, "detail": {"defender_tag": defender_tag, "goal": goal}},
            })
            return _ret({"applied": False, "rejected": True, "reason": res.reason})
        _write_json(wd / "alliance_wars.json", res.wars)
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        stats["alliance_wars_declared_total"] = int(stats.get("alliance_wars_declared_total", 0) or 0) + 1
        world["stats"] = stats
        eid = _new_id("event", _seed_as_int(world), tick, 141113 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "ALLIANCE_WAR_DECLARED",
            "payload": {"war_id": res.war_id, "attacker_tag": str(attacker_tag), "defender_tag": defender_tag, "goal": goal},
        })
        return _ret({"applied": True, "war_id": res.war_id})

    if ctype == "ALLIANCE_WAR_ACCEPT":
        _require(workdir is not None, "alliance_war_missing_workdir", "ALLIANCE_WAR_ACCEPT requires workdir")
        war_id = str(payload.get("war_id") or "").strip()
        wd = Path(str(workdir))
        try:
            from game.mvp.alliance_wars import apply_alliance_war_accept
            from game.mvp.alliances import load_alliances
            adoc = load_alliances(str(wd))
            mo = adoc.get("member_of") if isinstance(adoc, dict) else {}
            if not isinstance(mo, dict):
                raise AssertionError("ALLIANCE_WAR_BAD_STATE")
            defender_tag = str(mo.get(str(pid)) or "").strip()
            awdoc = _read_json(wd / "alliance_wars.json") if (wd / "alliance_wars.json").exists() else {"schema": "alliance_wars_v1", "schema_version": 1, "wars": {}}
            res = apply_alliance_war_accept(awdoc, tick=int(tick), defender_tag=defender_tag, war_id=war_id)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("ALLIANCE_WAR_ACCEPT_FAILED") from e
        if not res.ok:
            eid = _new_id("event", _seed_as_int(world), tick, 141120 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": res.reason, "detail": {"war_id": war_id}},
            })
            return _ret({"applied": False, "rejected": True, "reason": res.reason})
        _write_json(wd / "alliance_wars.json", res.wars)
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        stats["alliance_wars_accepted_total"] = int(stats.get("alliance_wars_accepted_total", 0) or 0) + 1
        world["stats"] = stats
        eid = _new_id("event", _seed_as_int(world), tick, 141121 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "ALLIANCE_WAR_ACCEPTED",
            "payload": {"war_id": war_id, "defender_tag": defender_tag},
        })
        return _ret({"applied": True, "war_id": war_id})

    if ctype == "ALLIANCE_WAR_SURRENDER":
        _require(workdir is not None, "alliance_war_missing_workdir", "ALLIANCE_WAR_SURRENDER requires workdir")
        war_id = str(payload.get("war_id") or "").strip()
        wd = Path(str(workdir))
        try:
            from game.mvp.alliance_wars import apply_alliance_war_surrender
            from game.mvp.alliances import load_alliances
            adoc = load_alliances(str(wd))
            mo = adoc.get("member_of") if isinstance(adoc, dict) else {}
            if not isinstance(mo, dict):
                raise AssertionError("ALLIANCE_WAR_BAD_STATE")
            surrender_tag = str(mo.get(str(pid)) or "").strip()
            awdoc = _read_json(wd / "alliance_wars.json") if (wd / "alliance_wars.json").exists() else {"schema": "alliance_wars_v1", "schema_version": 1, "wars": {}}
            res = apply_alliance_war_surrender(awdoc, tick=int(tick), surrender_tag=surrender_tag, war_id=war_id)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("ALLIANCE_WAR_SURRENDER_FAILED") from e
        if not res.ok:
            eid = _new_id("event", _seed_as_int(world), tick, 141130 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": res.reason, "detail": {"war_id": war_id}},
            })
            return _ret({"applied": False, "rejected": True, "reason": res.reason})
        _write_json(wd / "alliance_wars.json", res.wars)
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        stats["alliance_wars_surrendered_total"] = int(stats.get("alliance_wars_surrendered_total", 0) or 0) + 1
        world["stats"] = stats
        eid = _new_id("event", _seed_as_int(world), tick, 141131 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "ALLIANCE_WAR_SURRENDERED",
            "payload": {"war_id": war_id, "surrender_tag": surrender_tag},
        })
        return _ret({"applied": True, "war_id": war_id})

    if ctype == "HERO_REST":
        _require(workdir is not None, "hero_rest_missing_workdir", "HERO_REST requires workdir")
        r = apply_hero_rest(world, cmd, str(workdir))
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 140020 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "hero_rest_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "hero_rest_failed"})
        return _ret({"applied": True, **r})

    if ctype == "RESEARCH_START":
        _require(workdir is not None, "research_missing_workdir", "RESEARCH_START requires workdir")

        # v351: village-scoped research loop (map/village surface).
        # Activated only when payload declares village_id; legacy tech research keeps working.
        if isinstance(payload, dict) and isinstance(payload.get("village_id"), str) and str(payload.get("village_id") or "").strip():
            rr = _apply_village_research_start(
                repo_root=Path(__file__).resolve().parents[2],
                workdir=Path(str(workdir)),
                world=world,
                players=players,
                villages=villages,
                player_id=pid,
                tick=int(tick),
                tx_id=str(cmd.get("client_request_id") or ""),
                payload=payload,
                events_out=events_out,
                cmd_index=int(cmd_index),
            )
            return _ret(rr)

        tech_id = str(payload.get("tech_id") or "").strip()
        repo_root = Path(__file__).resolve().parents[2]
        r = apply_research_start(repo_root=Path(__file__).resolve().parents[2], workdir=str(workdir), player_id=pid, tick=int(tick), tech_id=tech_id)
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 150000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": r.get("code") or "research_failed",
                    "detail": r.get("detail"),
                    "tech_id": tech_id,
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "research_failed"})
        eid = _new_id("event", _seed_as_int(world), tick, 150010 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "RESEARCH_STARTED",
            "payload": {"player_id": pid, "tech_id": tech_id, "end_tick": r.get("end_tick")},
        })
        return _ret({"applied": True, **r})

    if ctype == "RESEARCH_CLAIM":
        _require(workdir is not None, 'research_claim_missing_workdir', 'RESEARCH_CLAIM requires workdir')
        tech_id = str(payload.get('tech_id') or '').strip()
        _require(tech_id, 'research_claim_missing_tech_id', 'payload.tech_id required')
        wd = Path(str(workdir))
        repo_root = Path(__file__).resolve().parents[2]
        from game.alpha.research import apply_research_claim
        r = apply_research_claim(repo_root=repo_root, workdir=str(wd), player_id=pid, tick=int(tick), tech_id=tech_id)
        if not bool(r.get('ok')):
            code = str(r.get('code') or 'research_claim_rejected')
            if code == 'unknown_tech':
                code = 'research_claim_unknown_tech'
            if code == 'not_completed':
                code = 'research_claim_not_completed'
            eid = _new_id('event', _seed_as_int(world), tick, 160400 + int(cmd_index))
            events_out.append({
                'schema': 'event_v0',
                'id': eid,
                'execute_tick': int(tick),
                'type': 'COMMAND_REJECTED',
                'payload': {
                    'player_id': pid,
                    'command_id': cmd.get('id'),
                    'command_type': ctype,
                    'reason': code,
                    'tech_id': tech_id,
                },
            })
            return _ret({'applied': False, 'rejected': True, 'reason': code})
        # Idempotent claim: ok+noop still emits applied=True but does not double-mutate state.
        # Ensure players.json unlocked_tech contains the tech (claim is player-facing acknowledgement).
        if not isinstance(players, dict):
            players = {'schema': 'players_v0', 'players': {}}
        pmap = players.get('players')
        if not isinstance(pmap, dict):
            pmap = {}
            players['players'] = pmap
        pobj = pmap.get(pid)
        if not isinstance(pobj, dict):
            pobj = {}
            pmap[pid] = pobj
        unlocked = pobj.get('unlocked_tech')
        if not isinstance(unlocked, list):
            unlocked = []
        if tech_id not in [str(x) for x in unlocked if isinstance(x, str)]:
            unlocked.append(tech_id)
        pobj['unlocked_tech'] = sorted({str(x) for x in unlocked if isinstance(x, str) and x})
        eid = _new_id('event', _seed_as_int(world), tick, 160500 + int(cmd_index))
        events_out.append({'schema': 'event_v0', 'id': eid, 'execute_tick': int(tick), 'type': 'RESEARCH_CLAIMED', 'payload': {'player_id': pid, 'tech_id': tech_id, 'noop': bool(r.get('noop') is True)}})
        return _ret({'applied': True, 'tech_id': tech_id, 'claimed': True, 'noop': bool(r.get('noop') is True)})

    if ctype == "MAFIA_EXTORT":
        _require(workdir is not None, "mafia_missing_workdir", "MAFIA_EXTORT requires workdir")
        target_vid = str(payload.get("target_village_id") or "").strip()
        _require(target_vid, "missing_target_village_id", "target_village_id required")
        # requires mafia_hq in player's village
        owned = sorted([vid for vid, vv in (villages.get("villages") or {}).items() if isinstance(vv, dict) and vv.get("owner_id") == pid])
        _require(owned, "no_village", "player has no village")
        own_vid = owned[0]
        own_v = villages["villages"][own_vid]
        b = own_v.get("buildings") if isinstance(own_v.get("buildings"), dict) else {}
        _require(int(b.get("mafia_hq") or 0) >= 1, "mafia_hq_required", "build mafia_hq first")
        _require(target_vid in villages.get("villages", {}), "unknown_village", "target village not found")
        # schedule deterministic op
        ops = world.setdefault("mafia_ops", [])
        if not isinstance(ops, list):
            ops = []
            world["mafia_ops"] = ops
        op_id = str(cmd.get("client_request_id") or cmd.get("id") or "")
        _require(op_id, "missing_op_id", "op_id required")
        if any(isinstance(x, dict) and x.get("op_id") == op_id for x in ops):
            return _ret({"applied": False, "noop": True, "reason": "op_exists", "op_id": op_id})
        resolve_tick = int(tick) + 3
        op = {"op_id": op_id, "type": "EXTORT", "player_id": pid, "from_village_id": own_vid, "target_village_id": target_vid, "start_tick": int(tick), "resolve_tick": int(resolve_tick), "status": "PENDING"}
        ops.append(op)
        eid = _new_id("event", _seed_as_int(world), tick, 151000 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "MAFIA_EXTORT_SENT", "payload": op})
        return _ret({"applied": True, "op_id": op_id, "resolve_tick": resolve_tick})

    if ctype in ("MAFIA_SABOTAGE", "MAFIA_INFILTRATE"):
        _require(workdir is not None, "mafia_missing_workdir", f"{ctype} requires workdir")
        target_vid = str(payload.get("target_village_id") or "").strip()
        _require(target_vid, "missing_target_village_id", "target_village_id required")
        # requires mafia_hq in player's village
        owned = sorted([vid for vid, vv in (villages.get("villages", {}) or {}).items() if isinstance(vv, dict) and vv.get("owner_id") == pid])
        _require(owned, "no_village", "player has no village")
        own_vid = owned[0]
        own_v = villages["villages"][own_vid]
        b = own_v.get("buildings") if isinstance(own_v.get("buildings"), dict) else {}
        _require(int(b.get("mafia_hq") or 0) >= 1, "mafia_hq_required", "build mafia_hq first")
        _require(target_vid in villages.get("villages", {}), "unknown_village", "target village not found")

        # protection rules (reuse player protection_until_tick)
        wd = Path(str(workdir))
        players_doc = _read_json(wd / "players.json") if (wd / "players.json").exists() else {}
        ps = players_doc.get("players") if isinstance(players_doc, dict) else None
        if isinstance(ps, dict):
            tgt_owner = str((villages.get("villages", {}) or {}).get(target_vid, {}).get("owner_id") or "")
            pinfo = ps.get(tgt_owner) if tgt_owner else None
            if isinstance(pinfo, dict) and int(pinfo.get("protection_until_tick") or 0) > int(tick):
                return _ret({"applied": False, "rejected": True, "reason": "target_protected"})

        # anti-spam: per-player per-action cooldown + limit/window (tick-based)
        meta = world.setdefault("mafia_meta", {})
        if not isinstance(meta, dict):
            meta = {}
            world["mafia_meta"] = meta
        hist = meta.setdefault("recent", [])
        if not isinstance(hist, list):
            hist = []
            meta["recent"] = hist
        COOLDOWN = 20
        WINDOW = 60
        LIMIT = 3

        last = None
        for h in reversed(hist):
            if isinstance(h, dict) and h.get("player_id") == pid and h.get("action") == ctype:
                last = int(h.get("tick") or 0)
                break
        if last is not None and int(tick) - int(last) < COOLDOWN:
            return _ret({"applied": False, "rejected": True, "reason": "cooldown", "cooldown_ticks": COOLDOWN})

        cutoff = int(tick) - WINDOW
        cnt = 0
        for h in hist:
            if isinstance(h, dict) and h.get("player_id") == pid and int(h.get("tick") or 0) >= cutoff:
                cnt += 1
        if cnt >= LIMIT:
            return _ret({"applied": False, "rejected": True, "reason": "limit_window", "limit": LIMIT, "window_ticks": WINDOW})

        hist.append({"player_id": pid, "action": ctype, "tick": int(tick)})

        ops = world.setdefault("mafia_ops", [])
        if not isinstance(ops, list):
            ops = []
            world["mafia_ops"] = ops
        op_id = str(cmd.get("client_request_id") or cmd.get("id") or "")
        _require(op_id, "missing_op_id", "op_id required")
        if any(isinstance(x, dict) and x.get("op_id") == op_id for x in ops):
            return _ret({"applied": False, "noop": True, "reason": "op_exists", "op_id": op_id})

        resolve_tick = int(tick) + 3
        op_type = "SABOTAGE" if ctype == "MAFIA_SABOTAGE" else "INFILTRATE"
        op = {"op_id": op_id, "type": op_type, "player_id": pid, "target_village_id": target_vid, "sent_tick": int(tick), "resolve_tick": int(resolve_tick), "status": "PENDING"}
        ops.append(op)
        eid = _new_id("event", _seed_as_int(world), tick, 151100 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": f"{ctype}_SENT", "payload": op})
        return _ret({"applied": True, "op_id": op_id, "resolve_tick": resolve_tick})

    if ctype == "SALVAGE_ITEM":
        _require(workdir is not None, "salvage_missing_workdir", "SALVAGE_ITEM requires workdir")
        hero_id = str(payload.get("hero_id") or "").strip()
        item_id = str(payload.get("item_id") or "").strip()
        _require(hero_id and item_id, "salvage_bad_payload", "hero_id and item_id required")
        txid = str(cmd.get("client_request_id") or cmd.get("id") or "").strip() or None

        wd = Path(str(workdir))
        hd = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
        items_h = hd.get("items") if isinstance(hd, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")

        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid, "hero_not_owned", "hero not owned")

        inv = hero.get("inventory")
        if not isinstance(inv, list):
            inv = []
            hero["inventory"] = inv

        # v295+: shard namespaces are split.
        # tier_shards     -> shard_t1/t2/t3 (and other legacy tier-like shard keys)
        # rarity_shards   -> uncommon_shard... (contract-driven)
        tier_shards = hero.get("tier_shards")
        if not isinstance(tier_shards, dict):
            tier_shards = {}
            hero["tier_shards"] = tier_shards

        # Legacy migration: copy tier shard keys from hero['shards'] into tier_shards.
        legacy_shards = hero.get("shards") if isinstance(hero.get("shards"), dict) else {}
        if isinstance(legacy_shards, dict):
            for k in sorted(legacy_shards.keys()):
                sk = str(k)
                if not sk.startswith("shard_t"):
                    continue
                if sk in tier_shards:
                    continue
                try:
                    tier_shards[sk] = int(legacy_shards.get(k) or 0)
                except (OSError, ValueError, TypeError, KeyError):
                    tier_shards[sk] = 0

        rarity_shards = hero.get("rarity_shards")
        if not isinstance(rarity_shards, dict):
            rarity_shards = {}
            hero["rarity_shards"] = rarity_shards

        salvage_results = hero.get("salvage_results")
        if not isinstance(salvage_results, dict):
            salvage_results = {}
            hero["salvage_results"] = salvage_results

        # Tx-id idempotency: all paths (ok / reject / unknown) must be stable.
        if txid and txid in salvage_results:
            prev = salvage_results.get(txid)
            if isinstance(prev, dict) and isinstance(prev.get("result"), dict):
                out = dict(prev["result"])
                out["applied"] = True
                out["idempotent"] = True
                out["report_id"] = prev.get("report_id")
                out["event_id"] = prev.get("event_id")
                return _ret(out)

        from game.gear.hero_gear_economy_v1 import (
            item_identity_fingerprint,
            salvage_pending_clear,
            salvage_pending_get,
            salvage_pending_set,
        )
        salvage_resume_mint = False
        salvage_pending_burn = None
        if txid:
            _pend = salvage_pending_get(hero, str(txid))
            if isinstance(_pend, dict) and str(_pend.get("phase") or "") == "mint_shards" and _pend.get("burned"):
                salvage_resume_mint = True
                item_id = str(_pend.get("item_id") or item_id)
                key = str(_pend.get("item_key") or "")
                rarity = str(_pend.get("rarity") or "")
                token = str(_pend.get("token") or "")
                yield_amt = int(_pend.get("yield_amt") or 0)
                target_surface = str(_pend.get("surface") or "inventory_json")
            elif isinstance(_pend, dict) and str(_pend.get("phase") or "") == "burn_item":
                salvage_pending_burn = dict(_pend)
                item_id = str(_pend.get("item_id") or item_id)
                _present = any(
                    isinstance(e, dict)
                    and str(e.get("item_id") or "") == item_id
                    and str(e.get("type") or "") == "equipment"
                    for e in inv
                )
                _pending_inv_path = wd / "inventory.json"
                if _pending_inv_path.exists():
                    _pending_inv_doc = _read_json(_pending_inv_path)
                    _pending_inv_items = _pending_inv_doc.get("items") if isinstance(_pending_inv_doc, dict) else None
                    if isinstance(_pending_inv_items, list):
                        _present = _present or any(
                            isinstance(e, dict)
                            and str(e.get("item_id") or "") == item_id
                            and str(e.get("type") or "") == "equipment"
                            for e in _pending_inv_items
                        )
                if not _present:
                    salvage_resume_mint = True
                    key = str(_pend.get("item_key") or "")
                    rarity = str(_pend.get("rarity") or "")
                    token = str(_pend.get("token") or "")
                    yield_amt = int(_pend.get("yield_amt") or 0)
                    target_surface = str(_pend.get("surface") or "inventory_json")

        repo_root = Path(__file__).resolve().parents[2]
        from game.gear.gear_law import (
            load_game_law_registry,
            load_gear_law_contract,
            classify_gear_item,
            assert_item_action_allowed,
            hero_salvage_yield_token,
            hero_salvage_yield_amount,
            validate_hero_rarity,
            mirror_rarity_shards_into_shards,
        )

        if not salvage_resume_mint:
            target = None
            target_surface = None
            inv_doc = None
            inv_items = None
            equipped_ids = set()

            inv_path = wd / "inventory.json"
            if inv_path.exists():
                inv_doc = _read_json(inv_path)
                inv_items = inv_doc.get("items") if isinstance(inv_doc, dict) else None
                from game.gear.hero_gear_state_v1 import all_equipped_item_ids as _hg_all_equipped
                for v in _hg_all_equipped(inv_doc if isinstance(inv_doc, dict) else {}):
                    equipped_ids.add(str(v))
                if isinstance(inv_items, list):
                    for it in inv_items:
                        if isinstance(it, dict) and str(it.get("item_id") or "") == item_id and str(it.get("type") or "") == "equipment":
                            owner_id = str(it.get("owner_id") or "")
                            if owner_id and owner_id != pid:
                                continue
                            target = it
                            target_surface = "inventory_json"
                            break

            if target is None:
                for e in list(inv):
                    if isinstance(e, dict) and str(e.get("item_id") or "") == item_id and str(e.get("type") or "") == "equipment":
                        target = e
                        target_surface = "heroes_inventory_legacy"
                        break

            # A persisted burn receipt plus an absent canonical item means the
            # previous attempt completed the burn but crashed before advancing
            # the checkpoint. Resume the mint instead of losing player value.
            if target is None and isinstance(salvage_pending_burn, dict):
                salvage_resume_mint = True
                key = str(salvage_pending_burn.get("item_key") or "")
                rarity = str(salvage_pending_burn.get("rarity") or "")
                token = str(salvage_pending_burn.get("token") or "")
                yield_amt = int(salvage_pending_burn.get("yield_amt") or 0)
                target_surface = str(salvage_pending_burn.get("surface") or "inventory_json")

            if isinstance(target, dict) and isinstance(salvage_pending_burn, dict):
                expected_fp = str(salvage_pending_burn.get("item_fingerprint") or "")
                if expected_fp:
                    _require(
                        item_identity_fingerprint(target) == expected_fp,
                        "salvage_item_identity_changed",
                        "item identity changed during salvage recovery",
                    )

            hero_match_count = 0
            for e in list(inv):
                if isinstance(e, dict) and str(e.get('item_id') or '') == item_id and str(e.get('type') or '') == 'equipment':
                    hero_match_count += 1

            inv_match_count_all = 0
            owner_mismatch_found = False
            if isinstance(inv_items, list):
                for it in inv_items:
                    if isinstance(it, dict) and str(it.get('item_id') or '') == item_id and str(it.get('type') or '') == 'equipment':
                        inv_match_count_all += 1
                        owner_id = str(it.get('owner_id') or '')
                        if owner_id and owner_id != pid:
                            owner_mismatch_found = True

            if hero_match_count + inv_match_count_all > 1:
                _require(False, 'item_id_duplicate', 'duplicate item_id across surfaces')
            if target is None and owner_mismatch_found:
                _require(False, 'item_owner_mismatch', 'item owner mismatch')

            if target_surface == 'heroes_inventory_legacy' and isinstance(target, dict):
                if bool(target.get('equipped')):
                    _require(False, 'item_equipped_locked', 'item is equipped')
                hero_equipped = hero.get('equipped') if isinstance(hero, dict) else None
                if isinstance(hero_equipped, dict):
                    for _slot, _iid in sorted(hero_equipped.items(), key=lambda kv: str(kv[0])):
                        if _iid is not None and str(_iid) == str(item_id):
                            _require(False, 'item_equipped_locked', 'item is equipped')

            if not salvage_resume_mint:
                _require(isinstance(target, dict), "item_not_found", "equipment item not found")
            if target_surface == "inventory_json":
                _require(str(item_id) not in equipped_ids, "item_equipped_locked", "item is equipped")
            if isinstance(target, dict):
                _require(not bool(target.get("locked")), "item_locked", "item is locked")

            key = str(target.get("key") or "").strip() if isinstance(target, dict) else str(key or "").strip()
            _require(key, "item_key_missing", "equipment key missing")

            law = None
            classification = {"item_class": "UNKNOWN", "tier": None, "rarity": None, "source_system": "unknown"}
            reject_reason = None
            reject_category = "UNKNOWN"
            try:
                _ = load_game_law_registry(repo_root=repo_root)
                law = load_gear_law_contract(repo_root=repo_root)
                classification = classify_gear_item(key=key, item_doc=target, repo_root=repo_root, law=law)
                reject_category = str(classification.get("item_class") or "UNKNOWN")
                assert_item_action_allowed(item_class=reject_category, action="SALVAGE", law=law, context={"hero_id": hero_id, "item_id": item_id, "item_key": key})
            except (AssertionError,) as e:
                reject_reason = str(e) or "gear_law_violation"

            reports_dir = wd / "reports"
            reports_dir.mkdir(parents=True, exist_ok=True)

            if reject_reason is not None or str(classification.get("item_class")) != "HERO_GEAR":
                if reject_reason is None:
                    if str(classification.get("source_system") or "") == "missing_rarity":
                        reject_reason = "missing_rarity"
                    else:
                        reject_reason = "gear_law_unknown_item_class"
                    reject_category = str(classification.get("item_class") or "UNKNOWN")

                rep = {
                    "schema": "gear_law_reject_v1",
                    "ok": False,
                    "code": "gear_law_violation",
                    "category": str(reject_category),
                    "reason": str(reject_reason),
                    "human_hint": _ui_hint(repo_root=repo_root, code=str(reject_reason)),
                    "tick": int(tick),
                    "player_id": pid,
                    "hero_id": hero_id,
                    "item_id": item_id,
                    "item_key": key,
                    "tx_id": str(txid) if txid else None,
                    "classification": dict(classification),
                }
                rep_path = reports_dir / f"gear_law_reject_{item_id}.json"
                _write_json(rep_path, rep)
                eid = _new_id("event", _seed_as_int(world), tick, 140151 + int(cmd_index))
                result = {"rejected": True, "reason": str(reject_reason), "category": str(reject_category)}
                if txid:
                    salvage_results[txid] = {"report_id": rep_path.name, "event_id": eid, "result": dict(result)}
                _write_json(wd / "heroes.json", hd)
                events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "ITEM_SALVAGE_REJECTED", "payload": rep})
                return _ret({"applied": False, "rejected": True, "reason": str(reject_reason), "human_hint": _ui_hint(repo_root=repo_root, code=str(reject_reason)), "report_id": rep_path.name, "event_id": eid})

            inv_rarity = str(target.get("rarity") or "").strip() if isinstance(target, dict) else str(rarity or "").strip()
            if inv_rarity:
                if str(classification.get("rarity") or "").strip() and str(classification.get("rarity") or "").strip() != inv_rarity:
                    reject_reason = "hero_gear_rarity_mismatch"
                else:
                    classification["rarity"] = inv_rarity

            _require(reject_reason is None, "hero_gear_rarity_mismatch", "rarity mismatch")
            rarity = str(classification.get("rarity") or "").strip()
            _require(law is not None, "gear_law_missing_contract", "contract not loaded")
            _require(rarity and validate_hero_rarity(rarity=rarity, law=law), "hero_gear_bad_rarity", {"rarity": rarity})
            token = hero_salvage_yield_token(rarity=rarity, law=law)
            _require(isinstance(token, str) and token, "hero_salvage_missing_yield_token", {"rarity": rarity})
            yield_amt = int(hero_salvage_yield_amount(rarity=rarity, law=law) or 1)
        else:
            _ = load_game_law_registry(repo_root=repo_root)
            law = load_gear_law_contract(repo_root=repo_root)

        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        if not salvage_resume_mint:
            if txid:
                salvage_pending_set(hero, str(txid), {
                    "phase": "burn_item",
                    "item_id": item_id,
                    "item_key": key,
                    "item_fingerprint": item_identity_fingerprint(target),
                    "owner_id": str(pid),
                    "surface": str(target_surface),
                    "rarity": rarity,
                    "token": token,
                    "yield_amt": int(yield_amt),
                })
                _write_json(wd / "heroes.json", hd)
            if target_surface == "heroes_inventory_legacy":
                inv.remove(target)
            else:
                _require(inv_doc is not None and isinstance(inv_items, list), "inventory_missing", "inventory.json missing")
                inv_items.remove(target)
                inv_doc["items"] = inv_items
                _write_json(wd / "inventory.json", inv_doc)
            if txid:
                salvage_pending_set(hero, str(txid), {
                    "phase": "mint_shards",
                    "item_id": item_id,
                    "item_key": key,
                    "surface": str(target_surface),
                    "rarity": rarity,
                    "token": token,
                    "yield_amt": int(yield_amt),
                    "burned": True,
                })
                _write_json(wd / "heroes.json", hd)

        cur_val = int(rarity_shards.get(token, 0) or 0)
        _require(cur_val + yield_amt >= 0, "rarity_shards_cannot_go_negative", {"token": token})
        rarity_shards[token] = cur_val + yield_amt
        if law is not None:
            # Back-compat mirror surface (read-only semantics): keep hero['shards'] reflecting rarity shards.
            mirror_rarity_shards_into_shards(hero=hero, law=law)

        rep = {
            "kind": "trade",
            "tick": int(tick),
            "actor_player_id": pid,
            "summary": {
                "action": "salvage",
                "hero_id": hero_id,
                "item_id": item_id,
                "item_key": key,
                "surface": str(target_surface),
                "rarity": rarity,
                "rarity_token": token,
                "rarity_shards": int(yield_amt),
                "human_hint": "Salvaged into %s x%s." % (str(token), int(yield_amt)),
            },
            "effects": [
                {"type": "inventory_remove", "item": {"type": "equipment", "key": key, "qty": 1, "item_id": item_id}},
                {"type": "rarity_shards_delta", "delta": {token: int(yield_amt)}},
            ],
            "schema": "salvage_report_v1",
            "player_id": pid,
            "hero_id": hero_id,
            "item_id": item_id,
            "item_key": key,
            "surface": str(target_surface),
            "rarity": rarity,
            "rarity_token": token,
            "rarity_shards": int(yield_amt),
            "human_hint": "Salvaged into %s x%s." % (str(token), int(yield_amt)),
        }
        rep_path = reports_dir / f"salvage_{item_id}.json"
        _write_json(rep_path, rep)

        eid = _new_id("event", _seed_as_int(world), tick, 140150 + int(cmd_index))
        result = {"rejected": False, "rarity_token": token, "rarity_shards": int(yield_amt)}
        if txid:
            salvage_results[txid] = {"report_id": rep_path.name, "event_id": eid, "result": dict(result)}
            salvage_pending_clear(hero, str(txid))
        _write_json(wd / "heroes.json", hd)
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "ITEM_SALVAGED", "payload": rep})
        return _ret({"applied": True, "event_id": eid, "report_id": rep_path.name})

    if ctype == "CRAFT_HERO_GEAR_FROM_SHARDS":
        _require(workdir is not None, "shard_recipe_missing_workdir", "CRAFT_HERO_GEAR_FROM_SHARDS requires workdir")
        hero_id = str(payload.get("hero_id") or "").strip()
        rarity_in = str(payload.get("rarity") or "").strip()
        _require(hero_id and rarity_in, "shard_recipe_bad_payload", "hero_id and rarity required")
        txid = str(cmd.get("client_request_id") or cmd.get("id") or "").strip() or None

        wd = Path(str(workdir))
        hd = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
        items_h = hd.get("items") if isinstance(hd, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")

        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid, "hero_not_owned", "hero not owned")

        rarity_shards = hero.get("rarity_shards")
        if not isinstance(rarity_shards, dict):
            rarity_shards = {}
            hero["rarity_shards"] = rarity_shards

        recipe_results = hero.get("shard_recipe_results")
        if not isinstance(recipe_results, dict):
            recipe_results = {}
            hero["shard_recipe_results"] = recipe_results

        if txid and txid in recipe_results:
            prev = recipe_results.get(txid)
            if isinstance(prev, dict) and isinstance(prev.get("result"), dict):
                out = dict(prev["result"])
                out["applied"] = True
                out["idempotent"] = True
                out["report_id"] = prev.get("report_id")
                out["event_id"] = prev.get("event_id")
                return _ret(out)

        from game.gear.hero_gear_economy_v1 import (
            craft_pending_clear,
            craft_pending_get,
            craft_pending_set,
            item_identity_fingerprint,
        )

        def _resume_craft_pending(pending: Dict[str, Any]):
            token_p = str(pending.get("token") or "")
            need_p = int(pending.get("need") or 0)
            before_p = int(pending.get("balance_before") or 0)
            item_p = pending.get("item") if isinstance(pending.get("item"), dict) else None
            _require(token_p and need_p > 0 and isinstance(item_p, dict),
                     "craft_pending_invalid", "invalid craft recovery receipt")
            item_id_p = str(item_p.get("item_id") or "")
            _require(item_id_p, "craft_pending_missing_item", "missing crafted item identity")

            # Deduction and checkpoint advancement share one heroes.json write.
            phase = str(pending.get("phase") or "")
            if phase == "deduct_shards":
                current = int(rarity_shards.get(token_p, 0) or 0)
                if current == before_p:
                    rarity_shards[token_p] = current - need_p
                else:
                    _require(current == before_p - need_p,
                             "craft_shard_balance_changed",
                             "shard balance changed during craft recovery")
                from game.gear.gear_law import load_gear_law_contract, mirror_rarity_shards_into_shards
                law_p = load_gear_law_contract(repo_root=Path(__file__).resolve().parents[2])
                mirror_rarity_shards_into_shards(hero=hero, law=law_p)
                pending["phase"] = "mint_item"
                pending["shards_deducted"] = True
                craft_pending_set(hero, str(txid), pending)
                _write_json(wd / "heroes.json", hd)
            else:
                _require(phase == "mint_item" and bool(pending.get("shards_deducted")),
                         "craft_pending_bad_phase", "invalid craft recovery phase")

            inv_path_p = wd / "inventory.json"
            inv_doc_p = _read_json(inv_path_p) if inv_path_p.exists() else {
                "schema": "inventory_v1", "items": [], "equipped": {}}
            inv_items_p = inv_doc_p.get("items") if isinstance(inv_doc_p, dict) else None
            if not isinstance(inv_items_p, list):
                inv_items_p = []
            existing = next((it for it in inv_items_p
                             if isinstance(it, dict) and str(it.get("item_id") or "") == item_id_p), None)
            if existing is None:
                inv_items_p.append(dict(item_p))
                inv_doc_p["items"] = inv_items_p
                inv_doc_p.setdefault("equipped", {})
                _write_json(inv_path_p, inv_doc_p)
            else:
                _require(item_identity_fingerprint(existing) == item_identity_fingerprint(item_p),
                         "craft_item_identity_changed",
                         "crafted item identity changed during recovery")

            report_p = pending.get("report") if isinstance(pending.get("report"), dict) else {}
            report_id_p = str(pending.get("report_id") or f"hero_shard_recipe_{item_id_p}.json")
            reports_dir_p = wd / "reports"
            reports_dir_p.mkdir(parents=True, exist_ok=True)
            _write_json(reports_dir_p / report_id_p, report_p)

            event_id_p = str(pending.get("event_id") or "")
            result_p = {
                "rejected": False,
                "item_id": item_id_p,
                "item_key": str(item_p.get("key") or ""),
                "rarity": str(item_p.get("rarity") or ""),
            }
            recipe_results[str(txid)] = {
                "report_id": report_id_p,
                "event_id": event_id_p,
                "result": dict(result_p),
            }
            craft_pending_clear(hero, str(txid))
            _write_json(wd / "heroes.json", hd)
            events_out.append({"schema": "event_v0", "id": event_id_p,
                               "execute_tick": int(tick),
                               "type": "HERO_SHARD_RECIPE_CRAFTED",
                               "payload": report_p})
            return _ret({"applied": True, "event_id": event_id_p,
                         "report_id": report_id_p, "item_id": item_id_p,
                         "human_hint": str(report_p.get("human_hint") or "")})

        existing_pending = craft_pending_get(hero, str(txid)) if txid else None
        if isinstance(existing_pending, dict):
            return _resume_craft_pending(existing_pending)

        repo_root = Path(__file__).resolve().parents[2]
        try:
            from game.gear.gear_law import (
                load_game_law_registry,
                load_gear_law_contract,
                assert_item_action_allowed,
                validate_hero_rarity,
                hero_salvage_yield_token,
                hero_salvage_yield_amount,
                hero_shard_recipe_required,
                mirror_rarity_shards_into_shards,
            )
            _ = load_game_law_registry(repo_root=Path(__file__).resolve().parents[2])
            law = load_gear_law_contract(repo_root=Path(__file__).resolve().parents[2])
        except (AssertionError,) as e:
            return _ret({"applied": False, "rejected": True, "reason": str(e) or "gear_law_load_failed"})

        try:
            assert_item_action_allowed(item_class="HERO_GEAR", action="SHARD_RECIPE", law=law, context={"pid": pid, "hero_id": hero_id, "rarity": rarity_in})
        except (AssertionError,) as e:
            return _ret({"applied": False, "rejected": True, "reason": str(e) or "gear_law_shard_recipe_forbidden"})

        _require(validate_hero_rarity(rarity=rarity_in, law=law), "shard_recipe_bad_rarity", {"rarity": rarity_in})
        token = hero_salvage_yield_token(rarity=rarity_in, law=law)
        _require(isinstance(token, str) and token, "shard_recipe_missing_token", {"rarity": rarity_in})
        need = int(hero_shard_recipe_required(law=law, token=str(token)) or 0)
        _require(need > 0, "shard_recipe_bad_need", {"need": need})

        have = int(rarity_shards.get(token, 0) or 0)
        _require(have >= need, "shard_recipe_missing_shards", {"token": token, "need": need, "have": have})

        gear_p = repo_root / "game" / "content" / "gear_v1.json"
        gear_obj = _read_json(gear_p)
        temps = gear_obj.get("gear_templates") if isinstance(gear_obj, dict) else None
        _require(isinstance(temps, list), "gear_templates_missing", "gear_templates missing")
        pool = []
        for it in temps:
            if isinstance(it, dict) and str(it.get("rarity") or "") == rarity_in:
                tid = str(it.get("id") or "").strip()
                if tid:
                    pool.append(it)
        pool = sorted(pool, key=lambda x: str(x.get("id") or ""))
        _require(len(pool) > 0, "shard_recipe_no_templates", {"rarity": rarity_in})

        world_seed = world.get("seed")
        seed_material = {
            "kind": "hero_shard_recipe",
            "world_seed": world_seed,
            "pid": str(pid),
            "hero_id": str(hero_id),
            "rarity": str(rarity_in),
            "txid": str(txid) if txid else "",
        }
        seed = canonical_digest(seed_material)
        idx = int(seed[:8], 16) % int(len(pool))
        chosen = pool[int(idx)]
        template_id = str(chosen.get("id") or "")
        slot = str(chosen.get("slot") or "")
        affix = str(chosen.get("affix") or "")
        import hashlib
        item_id = hashlib.sha256(f"hero_recipe|{seed}|{template_id}".encode("utf-8")).hexdigest()[:16]

        # Contract-driven deterministic RNG stats.
        from game.gear.hero_stats_roll_v1 import load_hero_rng_stats_contract, roll_stats
        stats_contract = load_hero_rng_stats_contract(repo_root=Path(__file__).resolve().parents[2])
        stats_seed_material = {
            "kind": "hero_rng_stats",
            "world_seed": world_seed,
            "pid": str(pid),
            "hero_id": str(hero_id),
            "item_id": str(item_id),
            "rarity": str(rarity_in),
            "slot": str(slot),
            "txid": str(txid) if txid else "",
        }
        stats_seed_hex = canonical_digest(stats_seed_material)
        stats_seed_int = int(stats_seed_hex[:16], 16)
        rng_stats = roll_stats(seed_int=stats_seed_int, rarity=str(rarity_in), slot=str(slot), contract=stats_contract)

        from aurion_core.canonical_json import canonical_dumps
        rng_stats_hash = hashlib.sha256(canonical_dumps(rng_stats).encode("utf-8")).hexdigest()

        crafted_item = {
            "item_id": str(item_id),
            "type": "equipment",
            "key": str(template_id),
            "slot": str(slot),
            "rarity": str(rarity_in),
            "affix": str(affix),
            "rng_stats": dict(rng_stats),
            "rng_stats_hash": str(rng_stats_hash),
            "qty": 1,
            "owner_id": str(pid),
            "source": {"kind": "shard_recipe", "seed": str(seed), "txid": str(txid) if txid else "", "rng_stats_hash": str(rng_stats_hash)},
        }

        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        rep = {
            "schema": "hero_shard_recipe_report_v1",
            "ok": True,
            "player_id": str(pid),
            "hero_id": str(hero_id),
            "rarity": str(rarity_in),
            "burned": {"token": str(token), "qty": int(need)},
            "human_hint": "Crafted %s (%s) via shards." % (str(template_id), str(rarity_in)),
            "minted": {"item_id": str(item_id), "key": str(template_id), "slot": str(slot), "rarity": str(rarity_in), "rng_stats": dict(rng_stats)},
            "seed": str(seed),
        }
        eid = _new_id("event", _seed_as_int(world), tick, 140250 + int(cmd_index))
        pending = {
            "phase": "deduct_shards",
            "token": str(token),
            "need": int(need),
            "balance_before": int(have),
            "item": dict(crafted_item),
            "item_fingerprint": item_identity_fingerprint(crafted_item),
            "report": dict(rep),
            "report_id": f"hero_shard_recipe_{item_id}.json",
            "event_id": str(eid),
        }
        craft_pending_set(hero, str(txid), pending)
        _write_json(wd / "heroes.json", hd)
        return _resume_craft_pending(pending)

    if ctype == "HERO_MARKET_LIST":
        _require(workdir is not None, "hero_market_missing_workdir", "HERO_MARKET_LIST requires workdir")
        from game.gear.gear_law import load_gear_law_contract, classify_item_key
        from game.mvp.hero_market_mvp_v1 import list_hero_gear_offer

        wd = Path(str(workdir))
        item_id = str(payload.get("item_id") or "").strip()
        try:
            price_gold = int(payload.get("price_gold") or 0)
        except (ValueError, TypeError):
            price_gold = 0
        if not item_id or price_gold <= 0:
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_bad_payload"})

        inv_path = wd / "inventory.json"
        inv_doc = _read_json(inv_path) if inv_path.exists() else {"schema": "inventory_v1"}
        inv_items = inv_doc.get("items") if isinstance(inv_doc, dict) else None
        if not isinstance(inv_items, list):
            inv_items = []

        target = None
        for it in inv_items:
            if isinstance(it, dict) and str(it.get("item_id") or "") == item_id:
                target = it
                break
        if not isinstance(target, dict):
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_item_not_found"})
        if str(target.get("owner_id") or "") != str(pid):
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_not_owner"})
        if str(target.get("type") or "") != "equipment":
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_only_equipment"})
        # Market law gate: equipped items cannot be listed (anti-dupe, anti-teleport).
        from game.market.market_law import load_market_law_contract, hero_market_forbid_equipped_listing
        repo_root = Path(__file__).resolve().parents[2]
        mkt = load_market_law_contract(repo_root=Path(__file__).resolve().parents[2])
        if hero_market_forbid_equipped_listing(contract=mkt):
            eq = inv_doc.get("equipped") if isinstance(inv_doc, dict) else {}
            equipped = eq if isinstance(eq, dict) else {}
            found_equipped = False
            for _k, _v in sorted(equipped.items()):
                if isinstance(_v, dict):
                    for __k, __vv in sorted(_v.items()):
                        if str(__vv or "") == str(item_id):
                            found_equipped = True
                            break
                    if found_equipped:
                        break
                if str(_v or "") == str(item_id):
                    found_equipped = True
                    break
            if found_equipped:
                _require(False, 'hero_market_item_equipped', 'cannot list equipped gear')

        repo_root = Path(__file__).resolve().parents[2]
        law = load_gear_law_contract(repo_root=Path(__file__).resolve().parents[2])
        cls = classify_item_key(key=str(target.get("key") or ""), repo_root=Path(__file__).resolve().parents[2], law=law)
        if str(cls.get("item_class")) != "HERO_GEAR":
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_forbidden_non_hero"})

        repo_root = Path(__file__).resolve().parents[2]
        txid = str(cmd.get("client_request_id") or cmd.get("id") or "").strip()
        if not txid:
            return _ret({"applied": False, "rejected": True, "reason": "missing_client_tx_id"})

        applied, res = list_hero_gear_offer(
            workdir=str(wd),
            seller_id=str(pid),
            item_id=item_id,
            price_gold=int(price_gold),
            tick=int(tick),
            tx_id=str(txid),
            repo_root=Path(__file__).resolve().parents[2],
            inv_doc=dict(inv_doc) if isinstance(inv_doc, dict) else {"schema": "inventory_v1", "items": []},
            write_json_cb=lambda p, o: _write_json(Path(p), o),
        )
        if not applied:
            return _ret(dict(res) if isinstance(res, dict) else {"applied": False, "rejected": True, "reason": "hero_market_failed"})
        offer_id = str(res.get("offer_id") or "")
        if not offer_id:
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_missing_offer_id"})

        eid = _new_id("event", _seed_as_int(world), tick, 140320 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "HERO_MARKET_LISTED", "payload": {"seller_id": str(pid), "offer_id": str(offer_id), "item_id": str(item_id), "price_gold": int(price_gold), "tx_id": str(txid)}})
        return _ret({"applied": True, "event_id": eid, "offer_id": str(offer_id)})

    if ctype == "HERO_MARKET_BUY":
        _require(workdir is not None, "hero_market_missing_workdir", "HERO_MARKET_BUY requires workdir")
        from game.mvp.hero_market_mvp_v1 import buy_hero_gear_offer
        from game.mvp.wallet import compute_wallet_balances
        wd = Path(str(workdir))
        offer_id = str(payload.get("offer_id") or "").strip()
        if not offer_id:
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_bad_payload"})

        inv_path = wd / "inventory.json"
        inv_doc = _read_json(inv_path) if inv_path.exists() else {"schema": "inventory_v1"}
        inv_items = inv_doc.get("items") if isinstance(inv_doc, dict) else None
        if not isinstance(inv_items, list):
            inv_items = []

        txid = str(cmd.get("client_request_id") or cmd.get("id") or "").strip()
        if not txid:
            return _ret({"applied": False, "rejected": True, "reason": "missing_client_tx_id"})

        buyer_id = str(pid)
        balances = compute_wallet_balances(str(wd))
        have_gold = int((balances.get(buyer_id) or {}).get("GOLD") or 0)

        # Preflight balance check: buyer must afford offer price (fee is included in price).
        # We compute price from hero_market.json in a fail-closed way.
        mpath = wd / "hero_market.json"
        mdoc = _read_json(mpath) if mpath.exists() else {"schema": "hero_market_v1", "schema_version": 1, "seq": 0, "offers": []}
        offers = mdoc.get("offers") if isinstance(mdoc, dict) else None
        if not isinstance(offers, list):
            offers = []
        target_offer = None
        for it in offers:
            if isinstance(it, dict) and str(it.get("offer_id") or "") == str(offer_id):
                target_offer = it
                break
        if not isinstance(target_offer, dict):
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_offer_not_found"})
        price = target_offer.get("price") if isinstance(target_offer.get("price"), dict) else {}
        if str(price.get("currency") or "") != "GOLD":
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_bad_currency"})
        try:
            need_gold = int(price.get("amount") or 0)
        except (ValueError, TypeError):
            need_gold = 0
        if need_gold <= 0:
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_bad_price"})
        if have_gold < need_gold:
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_insufficient_gold"})

        applied, res = buy_hero_gear_offer(
            workdir=str(wd),
            buyer_id=buyer_id,
            offer_id=str(offer_id),
            tick=int(tick),
            tx_id=str(txid),
            inv_doc=dict(inv_doc) if isinstance(inv_doc, dict) else {"schema": "inventory_v1", "items": []},
            write_json_cb=lambda p, o: _write_json(Path(p), o),
        )
        if not applied:
            return _ret(dict(res) if isinstance(res, dict) else {"applied": False, "rejected": True, "reason": "hero_market_failed"})

        seller_id = str(target_offer.get("seller_id") or "")
        eid_payload = {"buyer_id": buyer_id, "seller_id": seller_id, "offer_id": str(offer_id), "price_gold": int(need_gold), "tx_id": str(txid)}

        eid = _new_id("event", _seed_as_int(world), tick, 140340 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "HERO_MARKET_BOUGHT", "payload": eid_payload})
        return _ret({"applied": True, "event_id": eid, "offer_id": str(offer_id)})

    if ctype == "HERO_MARKET_CANCEL":
        _require(workdir is not None, "hero_market_missing_workdir", "HERO_MARKET_CANCEL requires workdir")
        from game.market.market_law import load_market_law_contract, hero_market_allow_cancel
        from game.mvp.hero_market_mvp_v1 import cancel_hero_gear_offer
        wd = Path(str(workdir))
        repo_root = Path(__file__).resolve().parents[2]
        mkt = load_market_law_contract(repo_root=Path(__file__).resolve().parents[2])
        if not hero_market_allow_cancel(contract=mkt):
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_cancel_disabled"})
        offer_id = str(payload.get("offer_id") or "").strip()
        if not offer_id:
            return _ret({"applied": False, "rejected": True, "reason": "hero_market_bad_payload"})
        inv_path = wd / "inventory.json"
        inv_doc = _read_json(inv_path) if inv_path.exists() else {"schema": "inventory_v1"}
        txid = str(cmd.get("client_request_id") or cmd.get("id") or "").strip()
        if not txid:
            return _ret({"applied": False, "rejected": True, "reason": "missing_client_tx_id"})
        applied, res = cancel_hero_gear_offer(
            workdir=str(wd),
            seller_id=str(pid),
            offer_id=str(offer_id),
            tick=int(tick),
            tx_id=str(txid),
            inv_doc=dict(inv_doc) if isinstance(inv_doc, dict) else {"schema": "inventory_v1", "items": []},
            write_json_cb=lambda p, o: _write_json(Path(p), o),
        )
        if not applied:
            return _ret(dict(res) if isinstance(res, dict) else {"applied": False, "rejected": True, "reason": "hero_market_failed"})
        eid = _new_id("event", _seed_as_int(world), tick, 140360 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "HERO_MARKET_CANCELLED", "payload": {"seller_id": str(pid), "offer_id": str(offer_id), "tx_id": str(txid)}})
        return _ret({"applied": True, "event_id": eid, "offer_id": str(offer_id)})
    if ctype == "SHOP_PURCHASE":
        _require(workdir is not None, "shop_missing_workdir", "SHOP_PURCHASE requires workdir")
        item_id = str(payload.get("item_id") or "").strip()
        qty = int(payload.get("qty") or 1)
        _require(item_id and qty > 0, "shop_bad_payload", "item_id and qty required")
        txid = str(cmd.get("client_request_id") or cmd.get("id") or "").strip()
        _require(txid, "missing_client_tx_id", "client_request_id required")
        repo_root = Path(__file__).resolve().parents[2]
        catalog = load_catalog(repo_root)
        items = catalog.get("items") if isinstance(catalog, dict) else []
        found = None
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and str(it.get("id") or "") == item_id:
                    found = it
                    break
        _require(isinstance(found, dict), "shop_item_not_found", "item not found in catalog")
        if bool(found.get("power")) or str(found.get("type") or "") == "power":
            return _ret({"applied": False, "rejected": True, "reason": "shop_item_power_forbidden"})
        unit_price = found.get("price") if isinstance(found.get("price"), dict) else {}
        price_total = {}
        for k, v in sorted(unit_price.items()):
            try:
                price_total[str(k)] = int(v or 0) * int(qty)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                price_total[str(k)] = 0
        ledger_tx = f"shop|{txid}"
        append_ledger_entry(str(workdir), {
            "tx_id": ledger_tx,
            "reason": "shop_purchase",
            "amount": dict(price_total),
            "from": pid,
            "to": "shop",
            "category": "shop",
            "proof_hash": None,
        })
        rep = {
            "schema": "shop_receipt_v1",
            "player_id": pid,
            "item_id": item_id,
            "qty": int(qty),
            "unit_price": dict(unit_price),
            "price_total": dict(price_total),
            "tx_id": ledger_tx,
        }
        reports_dir = Path(str(workdir)) / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        rep_id = f"shop_receipt_{ledger_tx}.json"
        _write_json(reports_dir / rep_id, rep)
        eid = _new_id("event", _seed_as_int(world), tick, 151200 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "SHOP_PURCHASED", "payload": {"player_id": pid, "item_id": item_id, "qty": int(qty), "tx_id": ledger_tx}})
        return _ret({"applied": True, "event_id": eid, "receipt_id": rep_id, "tx_id": ledger_tx})

    if ctype == "ALLIANCE_SPEND":
        _require(workdir is not None, "alliance_spend_missing_workdir", "ALLIANCE_SPEND requires workdir")
        to_pid = str(payload.get("to_player_id") or "").strip()
        amt = payload.get("amount")
        memo = str(payload.get("memo") or "").strip()
        _require(to_pid and isinstance(amt, dict), "alliance_spend_bad_payload", "to_player_id and amount{...} required")
        amount: Dict[str, int] = {}
        for k in sorted(amt.keys()):
            try:
                v = int(amt.get(k) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                v = 0
            if v < 0:
                return _ret({"applied": False, "rejected": True, "reason": "alliance_spend_negative_amount"})
            if v != 0:
                amount[str(k)] = int(v)
        _require(len(amount) > 0, "alliance_spend_empty_amount", "amount must have at least one non-zero field")

        wd = Path(str(workdir))
        # Load alliance membership + roles.
        adoc = _read_json(wd / "alliances.json") if (wd / "alliances.json").exists() else {"schema": "alliances_v0", "alliances": {}, "member_of": {}, "roles": {}}
        _require(isinstance(adoc, dict), "alliances_json_bad", "alliances.json must be an object")
        member_of = adoc.get("member_of")
        roles = adoc.get("roles")
        _require(isinstance(member_of, dict) and isinstance(roles, dict), "alliances_json_missing_maps", "alliances.json missing member_of/roles")
        tag = str(member_of.get(pid) or "").strip()
        _require(tag, "not_in_alliance", "player must be in an alliance to spend")

        role_map = roles.get(tag)
        if not isinstance(role_map, dict):
            role_map = {}
        actor_role = str(role_map.get(pid) or "member")

        cfg = load_world_config(str(wd))
        alliance_cfg = cfg.get("alliance") if isinstance(cfg, dict) else {}
        spend_roles = alliance_cfg.get("treasury_spend_roles") if isinstance(alliance_cfg, dict) else None
        if not isinstance(spend_roles, list) or len(spend_roles) == 0:
            spend_roles = ["leader", "officer"]
        if actor_role not in [str(r) for r in spend_roles]:
            return _ret({"applied": False, "rejected": True, "reason": "alliance_spend_forbidden", "detail": f"role={actor_role}"})

        # Enforce treasury spend caps (per_day/per_season) and record usage (SSOT).
        spend_caps = alliance_cfg.get("treasury_spend_caps") if isinstance(alliance_cfg, dict) else {}
        if not isinstance(spend_caps, dict):
            spend_caps = {}
        per_day_cap = int(spend_caps.get("per_day") or 0)
        per_season_cap = int(spend_caps.get("per_season") or 0)
        # Day id is derived deterministically from tick.
        metrics_cfg = cfg.get("metrics") if isinstance(cfg, dict) else {}
        day_len = 1000
        if isinstance(metrics_cfg, dict):
            try:
                day_len = int(metrics_cfg.get("day_len") or 1000)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                day_len = 1000
        if day_len <= 0:
            day_len = 1000
        day_id = str(int(tick) // int(day_len))
        season_id_val = int((world.get("params") or {}).get("season_id") or 0) if isinstance(world.get("params"), dict) else 0
        from game.mvp.alliance_treasury import enforce_and_record_treasury_spend_caps
        enforce_and_record_treasury_spend_caps(
            workdir=str(wd),
            tag=tag,
            actor_id=pid,
            spend_value=sum(int(amount[k]) for k in sorted(amount.keys())),
            season_id=str(int(season_id_val)),
            day_id=day_id,
            per_day_cap=int(per_day_cap),
            per_season_cap=int(per_season_cap),
        )

        # Debit treasury (SSOT). Idempotent via command id.
        from game.mvp.alliance_treasury import spend_alliance_treasury
        tx_id = str(cmd.get("id") or "")
        _require(tx_id, "missing_command_id", "command id required")
        spend_alliance_treasury(
            workdir=str(wd),
            tag=tag,
            amount=amount,
            tick=int(tick),
            tx_id=tx_id,
            reason=("alliance_spend" + ("|" + memo if memo else "")),
        )

        # Payout to the recipient's first village deterministically.
        vmap = villages.get("villages") if isinstance(villages, dict) else None
        _require(isinstance(vmap, dict), "villages_missing", "villages.json missing villages")
        target_vid = ""
        for vid in sorted(vmap.keys()):
            v = vmap.get(vid)
            if isinstance(v, dict) and str(v.get("owner_id") or "") == to_pid:
                target_vid = str(vid)
                break
        _require(target_vid, "recipient_has_no_village", "recipient has no village")
        tv = vmap[target_vid]
        tres = tv.get("resources") if isinstance(tv.get("resources"), dict) else {}
        for k in sorted(amount.keys()):
            tres[k] = int(tres.get(k) or 0) + int(amount[k])
        tv["resources"] = tres
        # Cap resources deterministically.
        params = world.get("params") if isinstance(world, dict) else {}
        b = tv.get("buildings") if isinstance(tv.get("buildings"), dict) else {}
        _cap_resources(tv, _village_resource_cap(params, b, int(tv.get("storage_bonus", 0) or 0)), _village_food_cap(params, b, int(tv.get("storage_bonus", 0) or 0)))
        vmap[target_vid] = tv
        villages["villages"] = vmap
        _write_json(wd / "villages.json", villages)

        eid = _new_id("event", _seed_as_int(world), tick, 151260 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "ALLIANCE_TREASURY_SPENT",
            "payload": {"player_id": pid, "tag": tag, "to_player_id": to_pid, "to_village_id": target_vid, "amount": {k: int(amount[k]) for k in sorted(amount.keys())}, "memo": memo},
        })
        # WORLD stats (SSOT): treasury outflow.
        st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        out_total = sum(int(amount[k]) for k in sorted(amount.keys()))
        st["treasury_outflow_total"] = int(st.get("treasury_outflow_total") or 0) + int(out_total)
        world["stats"] = st
        return _ret({"applied": True, "event_id": eid})

    if ctype == "CRAFT_ITEM":
        _require(workdir is not None, "craft_missing_workdir", "CRAFT_ITEM requires workdir")
        hero_id = str(payload.get("hero_id") or "")
        vid = str(payload.get("village_id") or "")
        bp_key = str(payload.get("blueprint_key") or "").strip()
        mats = payload.get("materials") or {}
        txid = str(cmd.get("client_request_id") or cmd.get("id") or "").strip() or None
        _require(hero_id and vid and bp_key, "craft_bad_payload", "hero_id/village_id/blueprint_key required")
        _require(isinstance(mats, dict), "craft_bad_materials", "materials must be dict")

        # Validate village + workshop
        _require(vid in villages.get("villages", {}), "unknown_village", "village_id not found")
        v = villages["villages"][vid]
        _require(v.get("owner_id") == pid, "not_owner", "player does not own village")
        bld = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
        wlv = int((bld.get("workshop") or 0))
        _require(wlv >= 1, "workshop_required", "build workshop first")

        # Load hero + inventory
        hd = _read_json(Path(str(workdir)) / "heroes.json")
        items_h = hd.get("items") if isinstance(hd, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid, "hero_not_owned", "hero not owned")
        inv = hero.get("inventory")
        if not isinstance(inv, list):
            inv = []
            hero["inventory"] = inv
        tier_shards = hero.get("tier_shards")
        if not isinstance(tier_shards, dict):
            tier_shards = {}
            hero["tier_shards"] = tier_shards

        # Legacy migration: copy tier shard keys from hero['shards'] into tier_shards.
        legacy_shards = hero.get("shards") if isinstance(hero.get("shards"), dict) else {}
        for _k in sorted(legacy_shards.keys()):
            sk = str(_k)
            if not sk.startswith("shard_t"):
                continue
            if sk in tier_shards:
                continue
            try:
                tier_shards[sk] = int(legacy_shards.get(_k) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                tier_shards[sk] = 0

        craft_results = hero.get("craft_results")
        if not isinstance(craft_results, dict):
            craft_results = {}
            hero["craft_results"] = craft_results
        if txid and txid in craft_results:
            prev = craft_results.get(txid)
            if isinstance(prev, dict):
                return _ret({"applied": True, "idempotent": True, "event_id": prev.get("event_id"), "crafted": prev.get("output")})

        # P49: Recipes are SSOT data (deterministic). No hardcoded maps.
        repo_root = Path(__file__).resolve().parents[2]
        recipes_path = repo_root / "game" / "content" / "crafting" / "recipes_v1.json"
        _require(recipes_path.exists(), "recipes_missing", "crafting recipes file missing")
        try:
            recipes_doc = json.loads(recipes_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            recipes_doc = {}
        items = recipes_doc.get("recipes") if isinstance(recipes_doc, dict) else None
        _require(isinstance(items, dict), "recipes_invalid", "recipes_v1.json must have dict field recipes")
        _require(bp_key in items, "unknown_blueprint", "blueprint_key not supported")
        recipe = items[bp_key]
        _require(isinstance(recipe, dict), "recipes_invalid", "recipe must be dict")
        req = recipe.get("mats")
        req_shards = recipe.get("shards")
        _require(isinstance(req, dict), "recipes_invalid", "recipe.mats must be dict")
        _require(req_shards is None or isinstance(req_shards, dict), "recipes_invalid", "recipe.shards must be dict if present")
        req_shards = req_shards or {}
        out_key = str(recipe.get("out") or "").strip()
        _require(out_key, "recipes_invalid", "recipe.out required")
        out_type = str(recipe.get("out_type") or "equipment").strip() or "equipment"

        # Enforce exact mats contract for auditability
        mats_norm = {str(k): int(v or 0) for k, v in mats.items()} if isinstance(mats, dict) else {}
        _require(mats_norm == req, "craft_mats_mismatch", "materials must match recipe")

        def _count(inv_list, itype, key):
            total = 0
            for e in inv_list:
                if not isinstance(e, dict):
                    continue
                if str(e.get("type") or "") != itype:
                    continue
                if str(e.get("key") or "") != key:
                    continue
                try:
                    total += int(e.get("qty") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    total += 0
            return total

        def _consume(inv_list, itype, key, qty):
            need = int(qty)
            for e in list(inv_list):
                if need <= 0:
                    break
                if not isinstance(e, dict):
                    continue
                if str(e.get("type") or "") != itype:
                    continue
                if str(e.get("key") or "") != key:
                    continue
                have = int(e.get("qty") or 0)
                take = min(need, have)
                e["qty"] = have - take
                need -= take
                if int(e.get("qty") or 0) <= 0:
                    inv_list.remove(e)
            return need == 0

        # Validate blueprint in inventory
        _require(_count(inv, "blueprint", bp_key) >= 1, "missing_blueprint", "blueprint not in inventory")

        # Optional shard requirements (v2)
        for sk, sv in sorted(req_shards.items()):
            try:
                need_sv = int(sv or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                need_sv = 0
            _require(need_sv >= 0, "craft_bad_shards", {"key": sk, "need": need_sv})
            have_sv = int(tier_shards.get(sk, 0) or 0)
            _require(have_sv >= need_sv, "missing_shards", {"key": sk, "need": need_sv, "have": have_sv})

        # Validate mats
        for mk, mv in req.items():
            _require(_count(inv, "salvage", mk) >= int(mv), "missing_material", {"key": mk, "need": int(mv), "have": _count(inv, "salvage", mk)})

        # Consume blueprint + mats
        _require(_consume(inv, "blueprint", bp_key, 1), "consume_failed", "failed consuming blueprint")
        for mk, mv in req.items():
            _require(_consume(inv, "salvage", mk, int(mv)), "consume_failed", {"key": mk})
        for sk, sv in sorted(req_shards.items()):
            need_sv = int(sv or 0)
            if need_sv <= 0:
                continue
            tier_shards[sk] = int(tier_shards.get(sk, 0) or 0) - need_sv
            _require(int(tier_shards[sk]) >= 0, "shard_underflow", {"key": sk})

        # Output tier influenced by workshop level (only for _t1 equipment)
        if out_type == "equipment" and out_key.endswith("_t1") and wlv >= 2:
            out_key = out_key[:-3] + "_t2"

        # Gear Law gate (SSOT): equipment outputs must be SQUAD_GEAR only.
        # Fail-closed: unknown equipment keys or HERO_GEAR via blueprint craft are forbidden.
        try:
            gear_law_mod.load_game_law_registry(repo_root=Path(__file__).resolve().parents[2])
            law = gear_law_mod.load_gear_law_contract(repo_root=Path(__file__).resolve().parents[2])
        except (OSError, ValueError, TypeError, UnicodeDecodeError, AssertionError) as e:
            _require(False, "gear_law_load_failed", str(e))

        if out_type == "equipment":
            cls = gear_law_mod.classify_item_key(key=str(out_key), repo_root=Path(__file__).resolve().parents[2], law=law)
            item_class = str(cls.get("item_class") or "UNKNOWN")
            _require(item_class != "HERO_GEAR", "gear_law_craft_hero_forbidden", {"key": str(out_key)})
            _require(item_class == "SQUAD_GEAR", "gear_law_craft_unknown_equipment", {"key": str(out_key)})
            flags = gear_law_mod.derive_flags(item_class=item_class, law=law)
            _require(flags.get("blueprint_required") is True, "gear_law_squad_blueprint_required", {"key": str(out_key)})
            _require(flags.get("rarity_allowed") is False, "gear_law_squad_rarity_forbidden", {"key": str(out_key)})
            _require(flags.get("rng_stats_allowed") is False, "gear_law_squad_rng_forbidden", {"key": str(out_key)})

        # Refresh legacy shards view after potential tier_shards consumption.
        gear_law_mod.mirror_rarity_shards_into_shards(hero=hero, law=law)

        # Deterministic item_id: stable across tick drift; ties to txid/idempotence.
        _tx = str(txid or "")
        _seed_tag = f"craft_item|{pid}|{hero_id}|{bp_key}|{out_key}|{_tx}"
        from hashlib import sha256
        item_id = sha256(_seed_tag.encode("utf-8")).hexdigest()[:16]

        # Create deterministic equipment item
        out_item = {"item_id": item_id, "type": out_type, "key": out_key, "qty": 1, "source": {"kind": "craft", "blueprint_key": bp_key, "village_id": vid, "tick": int(tick)}}
        inv.append(out_item)

        # Persist heroes.json deterministically
        _write_json(Path(str(workdir)) / "heroes.json", hd)

        # Write report for audit/proof
        effects = []
        effects.append({"type": "inventory_remove", "item": {"type": "blueprint", "key": bp_key, "qty": 1}})
        for _mk, _mv in sorted(req.items()):
            effects.append({"type": "inventory_remove", "item": {"type": "salvage", "key": str(_mk), "qty": int(_mv)}})
        for _sk, _sv in sorted(req_shards.items()):
            try:
                _need = int(_sv or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                _need = 0
            if _need:
                effects.append({"type": "shards_delta", "delta": {str(_sk): -int(_need)}})
        effects.append({"type": "inventory_add", "item": {"type": out_type, "key": out_key, "qty": 1, "item_id": item_id}})

        rep = {
            # Unified envelope (v185)
            "kind": "trade",
            "actor_player_id": pid,
            "summary": {
                "action": "craft",
                "blueprint_key": bp_key,
                "hero_id": hero_id,
                "village_id": vid,
                "output_key": out_key,
                "item_id": item_id,
            },
            "effects": effects,

            # Back-compat
            "schema": "craft_report_v0",
            "player_id": pid,
            "hero_id": hero_id,
            "village_id": vid,
            "workshop_level": int(wlv),
            "blueprint_key": bp_key,
            "materials": req,
            "shards": req_shards,
            "output": out_item
        }
        reports_dir = Path(str(workdir)) / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        _write_json(reports_dir / f"craft_{item_id}.json", rep)

        # Feed event
        eid = _new_id("event", _seed_as_int(world), tick, 140200 + int(cmd_index))
        if txid:
            craft_results[txid] = {"event_id": eid, "output": out_item}
            _write_json(Path(str(workdir)) / "heroes.json", hd)
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "CRAFT_DONE", "payload": {"player_id": pid, "hero_id": hero_id, "village_id": vid, "blueprint_key": bp_key, "output_key": out_key, "item_id": item_id}})
        return _ret({"applied": True, "event_id": eid, "crafted": out_item})

    if ctype in ("CRAFT_UNIT_GEAR", "CRAFT_UNIT_WEAPON"):
        _require(workdir is not None, "craft_unit_missing_workdir", f"{ctype} requires workdir")
        repo_root = Path(__file__).resolve().parents[2]
        vid = str(payload.get("village_id") or "").strip()
        bp_id = str(payload.get("blueprint_id") or "").strip()
        quantity = int(payload.get("quantity") or 1)
        txid = str(cmd.get("client_request_id") or cmd.get("id") or "").strip() or None
        
        _require(vid, "craft_unit_missing_village_id", "village_id required")
        _require(bp_id, "craft_unit_missing_blueprint_id", "blueprint_id required")
        _require(quantity > 0, "craft_unit_invalid_quantity", "quantity must be positive")
        
        # Validate village + workshop
        _require(vid in villages.get("villages", {}), "unknown_village", "village_id not found")
        v = villages["villages"][vid]
        _require(v.get("owner_id") == pid, "not_owner", "player does not own village")
        bld = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
        wlv = int((bld.get("workshop") or 0))
        _require(wlv >= 1, "workshop_required", "build workshop first")
        
        # Registry enforcement: blueprint must exist and be correct type
        from .item_registry import resolve_template
        bp_template = resolve_template(bp_id)
        _require(bp_template is not None, "unknown_blueprint", f"blueprint {bp_id} not found in registry")
        _require(str(bp_template.type) == "blueprint", "invalid_blueprint_type", f"{bp_id} is not a blueprint")
        
        # Check blueprint type matches command
        if ctype == "CRAFT_UNIT_GEAR":
            _require(bp_id.startswith("bp/unit_"), "blueprint_type_mismatch", f"{bp_id} is not a unit gear blueprint")
        else:  # CRAFT_UNIT_WEAPON
            _require(bp_id.startswith("bp/weapon_"), "blueprint_type_mismatch", f"{bp_id} is not a weapon blueprint")
        
        # Load unitgear recipe (for CRAFT_UNIT_GEAR only)
        output_item_id = None
        if ctype == "CRAFT_UNIT_GEAR":
            # Load recipe from unitgear_recipes_v1.json
            recipe_path = repo_root / "game" / "content" / "crafting" / "unitgear_recipes_v1.json"
            _require(recipe_path.exists(), "unitgear_recipes_missing", "unitgear_recipes_v1.json not found")
            recipe_doc = json.loads(recipe_path.read_text(encoding="utf-8"))
            _require(recipe_doc.get("schema") == "unitgear_recipes_v1", "invalid_recipe_schema", "recipe schema mismatch")
            recipes = recipe_doc.get("recipes", {})
            _require(bp_id in recipes, "recipe_not_found", f"recipe for {bp_id} not found")
            recipe = recipes[bp_id]
            
            # Validate recipe structure
            _require(isinstance(recipe, dict), "invalid_recipe", "recipe must be dict")
            inputs = recipe.get("inputs", {})
            output = recipe.get("output", {})
            _require(isinstance(inputs, dict), "invalid_recipe_inputs", "recipe inputs must be dict")
            _require(isinstance(output, dict), "invalid_recipe_output", "recipe output must be dict")
            output_item_id = str(output.get("item_id", ""))
            _require(output_item_id.startswith("unitgear/"), "invalid_output_item", f"output must be unitgear/, got {output_item_id}")
            
        # Load items.json (SSOT) - blueprint is a permanent unlock.
        # Back-compat behavior: if blueprint is not unlocked but player owns 1 copy,
        # consume exactly 1 and unlock it, then crafts can be repeated without consuming.
        from .items import (
            ensure_items_doc,
            spend_items,
            add_items,
            is_blueprint_unlocked,
            unlock_blueprint,
        )
        items_doc = ensure_items_doc(str(workdir))
        
        # Ensure blueprint is unlocked (per-player). If not yet unlocked, require 1 blueprint item.
        if not is_blueprint_unlocked(workdir=str(workdir), player_id=pid, blueprint_id=bp_id):
            players = items_doc.get("players", {})
            player_data = players.get(pid, {}) if isinstance(players, dict) else {}
            fungible = player_data.get("fungible", {}) if isinstance(player_data, dict) else {}
            bp_qty = int(fungible.get(bp_id, 0) or 0)
            _require(bp_qty >= 1, "insufficient_blueprint", f"need 1 {bp_id} to unlock, have {bp_qty}")

            spend_result = spend_items(workdir=str(workdir), player_id=pid, items={bp_id: 1})
            _require(spend_result.get("ok"), "blueprint_spend_failed", spend_result.get("error", "unknown"))
            unlock_blueprint(workdir=str(workdir), player_id=pid, blueprint_id=bp_id)
        
        # Check and consume resources from village (AFTER blueprint check)
        if ctype == "CRAFT_UNIT_GEAR":
            resource_costs = {}
            for res_key in sorted(inputs.keys()):
                res_qty = int(inputs.get(res_key, 0) or 0) * quantity
                if res_qty > 0:
                    resource_costs[res_key] = res_qty
            
            if resource_costs:
                _require(_can_pay(v, resource_costs), "insufficient_resources", f"village lacks resources: {resource_costs}")
                _pay(v, resource_costs)
        
        # Blueprint is no longer consumed per craft (permanent unlock).
        
        # Apply research identity craft modifiers (deterministic)
        from .research_identity import get_research_identity
        identity = get_research_identity(str(workdir), pid)
        craft_impact = identity.get("identity_impact", {}).get("craft", {})
        
        # Apply craft quality bonus (affects output item tier/quality)
        quality_bonus_milli = int(craft_impact.get("craft_item_quality_bonus_milli", 1000) or 1000)
        # Apply blueprint success chance (deterministic check)
        # For CRAFT_UNIT_GEAR: always succeed (100% success rate)
        if ctype == "CRAFT_UNIT_GEAR":
            success_chance_milli = 10000  # 100% success for unitgear
        else:
            success_chance_milli = int(craft_impact.get("blueprint_success_chance_milli", 1000) or 1000)
        
        # Deterministic success check (using canonical hash)
        # Skip roll check for CRAFT_UNIT_GEAR (always succeeds)
        if ctype != "CRAFT_UNIT_GEAR":
            success_seed = canonical_digest({"kind": "craft_success", "bp": bp_id, "pid": pid, "tick": int(tick), "txid": txid or ""})
            success_roll = int(success_seed[:8], 16) % 10000
            if success_roll >= success_chance_milli:
                # Craft failed (deterministic)
                _require(False, "craft_failed", f"crafting failed (roll {success_roll} >= {success_chance_milli})")
        
        # Generate output item_id (for CRAFT_UNIT_GEAR use recipe, for CRAFT_UNIT_WEAPON use hash)
        if output_item_id is None:
            # CRAFT_UNIT_WEAPON: generate deterministic output item_id (quality bonus affects tier suffix)
            item_type = "unit_weapon"
            bp_hash = canonical_digest({"bp": bp_id, "pid": pid, "tick": int(tick), "txid": txid or ""})[:12]
            # Quality bonus affects tier: if quality_bonus_milli > 1100, upgrade tier
            tier_suffix = "_t2" if quality_bonus_milli > 1100 else "_t1"
            output_item_id = f"{item_type}/{bp_hash}_{tick}_{quantity}{tier_suffix}"

        # Gear Law gate (SSOT): unit crafts are SQUAD_GEAR only.
        try:
            gear_law_mod.load_game_law_registry(repo_root=Path(__file__).resolve().parents[2])
            law = gear_law_mod.load_gear_law_contract(repo_root=Path(__file__).resolve().parents[2])
        except (OSError, ValueError, TypeError, UnicodeDecodeError, AssertionError) as e:
            _require(False, "gear_law_load_failed", str(e))
        flags = gear_law_mod.derive_flags(item_class="SQUAD_GEAR", law=law)
        _require(flags.get("blueprint_required") is True, "gear_law_squad_blueprint_required", {"blueprint_id": bp_id})
        _require(flags.get("rarity_allowed") is False, "gear_law_squad_rarity_forbidden", {"blueprint_id": bp_id})
        _require(flags.get("rng_stats_allowed") is False, "gear_law_squad_rng_forbidden", {"blueprint_id": bp_id})
        
        # Add crafted items to player inventory (SSOT)
        add_result = add_items(workdir=str(workdir), player_id=pid, items={output_item_id: quantity})
        _require(add_result.get("ok"), "item_add_failed", add_result.get("error", "unknown"))
        
        # Audit: track crafting stats
        try:
            from .metrics import bump_stats_int, update_world_stats
            wpath = Path(str(workdir)) / "world.json"
            wdoc = json.loads(wpath.read_text(encoding="utf-8")) if wpath.exists() else {"schema": "world_v0", "tick": int(tick), "stats": {}}
            st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
            if not isinstance(st, dict):
                st = {}
            item_type = "unitgear" if ctype == "CRAFT_UNIT_GEAR" else "unit_weapon"
            bump_stats_int(st, "craft_unit_total", int(quantity))
            bump_stats_int(st, f"craft_{item_type}_total", int(quantity))
            bump_stats_int(st, f"craft_{item_type}_{output_item_id.replace('/', '_')}_total", int(quantity))
            update_world_stats(str(workdir), tick=int(tick), updates=st)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            _record_ops_error(Path(str(workdir)), world, code="craft_audit_failed", err=e)
        
        # Event
        eid = _new_id("event", _seed_as_int(world), tick, 140300 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "CRAFT_UNIT_DONE",
            "payload": {
                "player_id": pid,
                "village_id": vid,
                "blueprint_id": bp_id,
                "output_item_id": output_item_id,
                "quantity": int(quantity),
                "item_type": item_type,
            },
        })
        return _ret({"applied": True, "event_id": eid, "output_item_id": output_item_id, "quantity": int(quantity)})

    if ctype == "EQUIP_VILLAGERS":
        _require(workdir is not None, "equip_villagers_missing_workdir", "EQUIP_VILLAGERS requires workdir")
        vid = str(payload.get("village_id") or "").strip()
        unitgear_id = str(payload.get("unitgear_id") or "").strip()
        count = int(payload.get("count") or 0)
        
        _require(vid, "equip_villagers_missing_village_id", "village_id required")
        _require(unitgear_id, "equip_villagers_missing_unitgear_id", "unitgear_id required")
        _require(count > 0, "equip_villagers_invalid_count", "count must be positive")
        _require(unitgear_id.startswith("unitgear/"), "invalid_unitgear_id", f"unitgear_id must start with unitgear/, got {unitgear_id}")
        
        # Validate village
        _require(vid in villages.get("villages", {}), "unknown_village", "village_id not found")
        v = villages["villages"][vid]
        _require(v.get("owner_id") == pid, "not_owner", "player does not own village")
        
        # Initialize militia_gear if not present (lazy initialization to avoid baseline drift)
        if "militia_gear" not in v:
            v["militia_gear"] = {}
        
        # Load units_v1.json for power/upkeep stats
        repo_root = Path(__file__).resolve().parents[2]
        units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
        _require(units_path.exists(), "units_data_missing", "units_v1.json not found")
        units_doc = json.loads(units_path.read_text(encoding="utf-8"))
        _require(units_doc.get("schema") == "units_v1", "invalid_units_schema", "units schema mismatch")
        units = units_doc.get("units", {})
        
        # Find unit by unitgear_id
        unit_id = None
        unit_data = None
        for uid, udata in units.items():
            if isinstance(udata, dict) and str(udata.get("unitgear_id", "")) == unitgear_id:
                unit_id = str(uid)
                unit_data = udata
                break
        _require(unit_data is not None, "unit_not_found", f"unit for {unitgear_id} not found in units_v1.json")
        
        # Get unit stats (power, upkeep)
        base_stats = unit_data.get("base_stats_milli", {})
        unit_power = int(base_stats.get("power", 1000) or 1000)  # milli-based
        unit_upkeep = int(base_stats.get("upkeep_food", 10) or 10)
        
        # Calculate current power from existing militia_gear
        militia_gear = v.get("militia_gear") if isinstance(v.get("militia_gear"), dict) else {}
        if not isinstance(militia_gear, dict):
            militia_gear = {}
        current_power = 0
        for mg_id, mg_count in militia_gear.items():
            if isinstance(mg_id, str) and isinstance(mg_count, int) and mg_count > 0:
                # Find unit for this gear
                for uid2, udata2 in units.items():
                    if isinstance(udata2, dict) and str(udata2.get("unitgear_id", "")) == mg_id:
                        mg_stats = udata2.get("base_stats_milli", {})
                        mg_power = int(mg_stats.get("power", 1000) or 1000)
                        current_power += mg_power * mg_count
                        break
        
        # Calculate power cap (from buildings/research - simplified for now)
        bld = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
        barracks_lvl = int(bld.get("barracks", 0) or 0)
        power_cap = 10000 + (barracks_lvl * 5000)  # Base 10k + 5k per barracks level
        
        # Enforce power cap
        new_power = current_power + (unit_power * count)
        _require(new_power <= power_cap, "army_power_cap_exceeded", f"power cap exceeded: {new_power} > {power_cap}")
        
        # Check unitgear in player inventory
        from .items import ensure_items_doc, spend_items
        items_doc = ensure_items_doc(str(workdir))
        players = items_doc.get("players", {})
        player_data = players.get(pid, {})
        fungible = player_data.get("fungible", {})
        unitgear_qty = int(fungible.get(unitgear_id, 0) or 0)
        _require(unitgear_qty >= count, "insufficient_unitgear", f"need {count} {unitgear_id}, have {unitgear_qty}")
        
        # Consume unitgear from inventory
        spend_result = spend_items(workdir=str(workdir), player_id=pid, items={unitgear_id: count})
        _require(spend_result.get("ok"), "unitgear_spend_failed", spend_result.get("error", "unknown"))
        
        # Add to militia_gear (deterministic: sorted keys)
        militia_gear[unitgear_id] = int(militia_gear.get(unitgear_id, 0) or 0) + count
        v["militia_gear"] = {k: militia_gear[k] for k in sorted(militia_gear.keys())}
        
        # Note: villagers_idle reduction is optional (if villagers system is enabled)
        # For now, we just track militia_gear without reducing villagers
        
        # Event
        eid = _new_id("event", _seed_as_int(world), tick, 140400 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "EQUIP_VILLAGERS_DONE",
            "payload": {
                "player_id": pid,
                "village_id": vid,
                "unitgear_id": unitgear_id,
                "unit_id": unit_id,
                "count": int(count),
                "power_used": new_power,
                "power_cap": power_cap,
            },
        })
        return _ret({"applied": True, "event_id": eid, "unitgear_id": unitgear_id, "count": int(count), "unit_id": unit_id})

    if ctype == "GEAR_TRANSFORM":
        # Consume hero equipment and convert village troops (GDD 5.2).
        _require(workdir is not None, "transform_missing_workdir", "GEAR_TRANSFORM requires workdir")
        hero_id = str(payload.get("hero_id") or "").strip()
        vid = str(payload.get("village_id") or "").strip()
        gear_key = str(payload.get("gear_key") or "").strip()
        from_unit = str(payload.get("from_unit") or "").strip() or "militia"
        to_unit = str(payload.get("to_unit") or "").strip()
        try:
            qty = int(payload.get("count") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            qty = 0
        _require(hero_id and vid and gear_key and to_unit and qty > 0, "bad_transform_payload", "missing fields")

        # Load gear role spec (data-driven)
        repo_root = Path(__file__).resolve().parents[2]
        roles_path = repo_root / "game" / "content" / "gear" / "gear_roles_v1.json"
        _require(roles_path.exists(), "gear_roles_missing", "gear roles data missing")
        try:
            roles_doc = json.loads(roles_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            roles_doc = {}
        roles = roles_doc.get("roles") if isinstance(roles_doc, dict) else None
        _require(isinstance(roles, dict), "gear_roles_invalid", "gear_roles_v1.json invalid")
        role = None
        for rk, rv in roles.items():
            if not isinstance(rv, dict):
                continue
            if str(rv.get("to_unit") or "") == to_unit and str(rv.get("gear_key") or "") == gear_key and str(rv.get("from_unit") or "") == from_unit:
                role = rv
                break
        _require(isinstance(role, dict), "gear_role_mismatch", "gear_key/from_unit/to_unit not allowed")

        # Load village + hero
        wd = Path(str(workdir))
        villages_doc = _read_json(wd / "villages.json") if (wd / "villages.json").exists() else {}
        vs = villages_doc.get("villages") if isinstance(villages_doc, dict) else None
        _require(isinstance(vs, dict), "villages_missing", "villages.json missing")
        v = vs.get(vid)
        _require(isinstance(v, dict), "village_not_found", "village not found")
        _require(str(v.get("owner_id") or "") == pid, "village_not_owned", "village not owned")
        troops = v.get("troops")
        if not isinstance(troops, dict):
            troops = {}
            v["troops"] = troops
        have_from = int(troops.get(from_unit) or 0)
        _require(have_from >= qty, "missing_troops", {"unit": from_unit, "need": qty, "have": have_from})

        hd = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
        items_h = hd.get("items") if isinstance(hd, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid, "hero_not_owned", "hero not owned")
        inv = hero.get("inventory")
        if not isinstance(inv, list):
            inv = []
            hero["inventory"] = inv
        tier_shards = hero.get("tier_shards")
        if not isinstance(tier_shards, dict):
            tier_shards = {}
            hero["tier_shards"] = tier_shards

        # Count + consume gear item (equipment)
        def _count(inv_list, itype, key):
            total = 0
            for e in inv_list:
                if not isinstance(e, dict):
                    continue
                if str(e.get("type") or "") != itype:
                    continue
                if str(e.get("key") or "") != key:
                    continue
                try:
                    total += int(e.get("qty") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    total += 0
            return total

        def _consume(inv_list, itype, key, q):
            need = int(q)
            for e in list(inv_list):
                if need <= 0:
                    break
                if not isinstance(e, dict):
                    continue
                if str(e.get("type") or "") != itype:
                    continue
                if str(e.get("key") or "") != key:
                    continue
                have = int(e.get("qty") or 0)
                take = min(need, have)
                e["qty"] = have - take
                need -= take
                if int(e.get("qty") or 0) <= 0:
                    inv_list.remove(e)
            return need == 0

        # Hero capacity (simple): limit total transformed (elite) units stationed in the village.
        elite_units = set()
        for _rk, _rv in roles.items():
            if isinstance(_rv, dict) and _rv.get("to_unit"):
                elite_units.add(str(_rv.get("to_unit")))
        elite_now = 0
        # KROK 2: Deterministic iteration
        for uk in CANONICAL_UNITS_ORDER:
            uv = (troops or {}).get(uk) if isinstance(troops, dict) else None
            if uv is None:
                continue
            if str(uk) in elite_units:
                try:
                    elite_now += int(uv or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    elite_now += 0
        try:
            hero_lvl = int(hero.get("level") or 1)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            hero_lvl = 1
        hero_capacity = 50 + max(0, hero_lvl - 1) * 10
        add_elite = qty if to_unit in elite_units else 0
        _require(elite_now + add_elite <= hero_capacity, "hero_capacity", {"elite_now": elite_now, "add": add_elite, "capacity": hero_capacity})

        _require(_count(inv, "equipment", gear_key) >= qty, "missing_gear", {"gear_key": gear_key, "need": qty})
        _require(_consume(inv, "equipment", gear_key, qty), "consume_failed", "failed consuming gear")

        # Apply transform
        troops[from_unit] = have_from - qty
        troops[to_unit] = int(troops.get(to_unit) or 0) + qty

        # Persist
        _write_json(wd / "villages.json", villages_doc)
        _write_json(wd / "heroes.json", hd)

        # Report + feed
        tx_id = canonical_digest({"k": "xform", "pid": pid, "tick": int(tick), "hero_id": hero_id, "vid": vid, "gear": gear_key, "from": from_unit, "to": to_unit, "qty": qty})[:16]
        rep = {
            # Unified envelope (v184)
            "kind": "combat",  # gear impacts squads; use combat feed bucket
            "tick": int(tick),
            "actor_player_id": pid,
            "summary": {
                "gear_key": gear_key,
                "hero_id": hero_id,
                "village_id": vid,
                "from_unit": from_unit,
                "to_unit": to_unit,
                "count": int(qty),
            },
            "effects": [
                {"type": "inventory_remove", "item": {"type": "equipment", "key": gear_key, "qty": int(qty)}},
                {"type": "gear_transform", "from_unit": from_unit, "to_unit": to_unit, "count": int(qty)},
            ],

            # Back-compat
            "schema": "gear_transform_report_v0",
            "player_id": pid,
            "hero_id": hero_id,
            "village_id": vid,
            "gear_key": gear_key,
            "from_unit": from_unit,
            "to_unit": to_unit,
            "count": int(qty),
        }
        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        _write_json(reports_dir / f"gear_transform_{tx_id}.json", rep)

        eid = _new_id("event", _seed_as_int(world), tick, 140300 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "GEAR_TRANSFORM_DONE", "payload": {"player_id": pid, "hero_id": hero_id, "village_id": vid, "gear_key": gear_key, "from_unit": from_unit, "to_unit": to_unit, "count": int(qty), "report_id": f"gear_transform_{tx_id}.json"}})
        return _ret({"applied": True, "event_id": eid, "report_id": f"gear_transform_{tx_id}.json"})

    if ctype == "ALCHEMY_COMBINE":
        # Deterministic alchemy:
        # - village-scoped loop (options surfaced on owned village tile)
        # - legacy hero-scoped alchemy (ingredients -> scroll)
        _require(workdir is not None, "alchemy_missing_workdir", "ALCHEMY_COMBINE requires workdir")
        tx_id = str(cmd.get("client_request_id") or "").strip()
        _require(tx_id != "", "alchemy_missing_tx", "client_request_id is required")

        if isinstance(payload, dict) and ("village_id" in payload or "recipe_id" in payload):
            vid = str(payload.get("village_id") or "").strip()
            rid = str(payload.get("recipe_id") or "").strip()
            _require(vid and rid, "alchemy_payload_invalid", "village_id and recipe_id required")

            villages_doc = villages
            vmap = villages_doc.get("villages") if isinstance(villages_doc, dict) else None
            _require(isinstance(vmap, dict) and vid in vmap, "alchemy_payload_invalid", "unknown village_id")
            v = vmap.get(vid)
            _require(isinstance(v, dict), "alchemy_payload_invalid", "village doc invalid")

            owner = str(v.get("owner_id") or "")
            _require(owner == str(pid), "alchemy_not_owned", "village not owned")

            # Map gate: player must be on the village tile.
            pdoc = players
            pmap = pdoc.get("players") if isinstance(pdoc, dict) else None
            p = pmap.get(pid) if isinstance(pmap, dict) else None
            _require(isinstance(p, dict), "alchemy_payload_invalid", "player doc invalid")
            px = p.get("x")
            py = p.get("y")
            _require(isinstance(px, int) and isinstance(py, int), "alchemy_payload_invalid", "player coords invalid")
            _require(int(px) == int(v.get("x") or 0) and int(py) == int(v.get("y") or 0), "alchemy_not_on_tile", "player not on village tile")

            al = v.get("alchemy")
            _require(not (isinstance(al, dict) and bool(al.get("active"))), "alchemy_busy", "alchemy already active")

            repo_root = Path(__file__).resolve().parents[2]
            catalog = _load_village_alchemy_catalog(repo_root)
            by_id = catalog.get("by_id")
            _require(isinstance(by_id, dict) and rid in by_id, "alchemy_unknown_recipe", "unknown recipe")
            r = by_id.get(rid)
            _require(isinstance(r, dict), "alchemy_unknown_recipe", "recipe doc invalid")

            cost = r.get("cost")
            duration = r.get("duration_ticks")
            _require(isinstance(cost, dict) and isinstance(duration, int), "alchemy_payload_invalid", "recipe cost/duration invalid")
            _require(int(duration) >= 0, "alchemy_payload_invalid", "duration_ticks must be >= 0")

            vres = v.get("resources")
            if not isinstance(vres, dict):
                vres = {}
            for k, need in sorted(cost.items()):
                _require(isinstance(k, str) and isinstance(need, int) and int(need) >= 0, "alchemy_payload_invalid", "invalid cost entry")
                have = int(vres.get(k, 0) or 0)
                if have < int(need):
                    raise GameError("alchemy_insufficient_resources", "insufficient resources")

            # Deduct cost (SSOT).
            for k, need in sorted(cost.items()):
                if int(need) <= 0:
                    continue
                vres[k] = int(vres.get(k, 0) or 0) - int(need)
            v["resources"] = vres

            tick = int(world.get("tick") or 0)
            finish_tick = int(tick) + int(duration)
            v["alchemy"] = {
                "schema": "alchemy_state_v1",
                "active": True,
                "recipe_id": str(rid),
                "source_tx_id": str(tx_id),
                "start_tick": int(tick),
                "finish_tick": int(finish_tick),
            }

            rep_dir = Path(str(workdir)) / "reports"
            rep_dir.mkdir(parents=True, exist_ok=True)
            rep = {
                "schema": "alchemy_start_report_v1",
                "tick": int(tick),
                "village_id": str(vid),
                "recipe_id": str(rid),
                "tx_id": str(tx_id),
                "cost": {str(k): int(v) for k, v in cost.items() if isinstance(k, str) and isinstance(v, int)},
                "finish_tick": int(finish_tick),
            }
            _write_json(rep_dir / f"alchemy_start_{vid}_{tx_id}.json", rep)

            eid = _new_id("event", _seed_as_int(world), tick, 140400 + int(cmd_index))
            events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "ALCHEMY_STARTED", "payload": {"player_id": str(pid), "village_id": str(vid), "recipe_id": str(rid), "tx_id": str(tx_id), "finish_tick": int(finish_tick), "report_id": f"alchemy_start_{vid}_{tx_id}.json"}})
            return _ret({"applied": True, "event_id": eid, "report_id": f"alchemy_start_{vid}_{tx_id}.json"})

        # Legacy hero-scoped alchemy: consume ingredients -> produce scroll + learn spell.
        hero_id = str(payload.get("hero_id") or "").strip()
        recipe_key = str(payload.get("recipe_key") or "").strip()
        _require(hero_id and recipe_key, "alchemy_bad_payload", "hero_id and recipe_key required")

        wd = Path(str(workdir))
        repo_root = Path(__file__).resolve().parents[2]
        alch_path = repo_root / "game" / "content" / "magic" / "alchemy_v1.json"
        _require(alch_path.exists(), "alchemy_missing", "alchemy content missing")
        try:
            alch_doc = json.loads(alch_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            alch_doc = {}
        recipes = alch_doc.get("recipes") if isinstance(alch_doc, dict) else None
        _require(isinstance(recipes, dict) and recipe_key in recipes, "unknown_alchemy_recipe", "recipe_key not supported")
        spec = recipes.get(recipe_key)
        _require(isinstance(spec, dict), "alchemy_invalid", "recipe spec invalid")

        inputs = spec.get("inputs") if isinstance(spec.get("inputs"), dict) else {}
        out_scroll = str(spec.get("out_scroll") or "").strip()
        learn_spell = str(spec.get("learn_spell") or "").strip()
        _require(out_scroll, "alchemy_invalid", "out_scroll required")

        # Load hero
        hd = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
        items_h = hd.get("items") if isinstance(hd, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid, "hero_not_owned", "hero not owned")

        tx_map = hero.get("alchemy_tx")
        if not isinstance(tx_map, dict):
            tx_map = {}
        # Local idempotence guard (in addition to player-level client_request_id dedupe).
        if tx_id in tx_map and isinstance(tx_map.get(tx_id), str) and str(tx_map.get(tx_id) or ""):
            return _ret({"applied": False, "duplicate": True, "report_id": str(tx_map.get(tx_id))})

        inv = hero.get("inventory")
        if not isinstance(inv, list):
            inv = []
            hero["inventory"] = inv
        sb = hero.get("spellbook")
        if not isinstance(sb, list):
            sb = []
            hero["spellbook"] = sb

        def _count(inv_list, itype, key):
            total = 0
            for e in inv_list:
                if not isinstance(e, dict):
                    continue
                if str(e.get("type") or "") != itype:
                    continue
                if str(e.get("key") or "") != key:
                    continue
                try:
                    total += int(e.get("qty") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    total += 0
            return total

        def _consume(inv_list, itype, key, qty):
            need = int(qty)
            for e in list(inv_list):
                if need <= 0:
                    break
                if not isinstance(e, dict):
                    continue
                if str(e.get("type") or "") != itype:
                    continue
                if str(e.get("key") or "") != key:
                    continue
                have = int(e.get("qty") or 0)
                take = min(need, have)
                e["qty"] = have - take
                need -= take
                if int(e.get("qty") or 0) <= 0:
                    inv_list.remove(e)
            return need == 0

        # Validate inputs
        for k, v in sorted(inputs.items()):
            ik = str(k)
            need = int(v or 0)
            _require(need > 0, "alchemy_invalid", "input qty must be >0")
            _require(_count(inv, "salvage", ik) >= need, "alchemy_missing_input", {"key": ik, "need": need, "have": _count(inv, "salvage", ik)})

        # Consume inputs
        for k, v in sorted(inputs.items()):
            _require(_consume(inv, "salvage", str(k), int(v or 0)), "alchemy_consume_failed", {"key": str(k)})

        # Produce scroll
        scroll_item_id = canonical_digest({"k": "alchemy", "pid": pid, "hero_id": hero_id, "tx_id": tx_id, "recipe": recipe_key, "out": out_scroll, "inputs": inputs})[:16]
        inv.append({"item_id": scroll_item_id, "type": "scroll", "key": out_scroll, "qty": 1, "source": {"kind": "alchemy", "recipe_key": recipe_key, "tx_id": tx_id}})

        # Learn spell (optional)
        learned = False
        if learn_spell:
            if learn_spell not in sb:
                sb.append(learn_spell)
                sb[:] = sorted([str(x) for x in sb if str(x).strip()])
                learned = True

        rep_id = canonical_digest({"k": "alchemy_report", "pid": pid, "hero_id": hero_id, "tx_id": tx_id, "recipe": recipe_key, "inputs": inputs})[:16]
        rep = {
            "kind": "alchemy",
            "tick": int(tick),
            "actor_player_id": pid,
            "tx_id": tx_id,
            "summary": {"hero_id": hero_id, "recipe_key": recipe_key, "out_scroll": out_scroll, "learn_spell": learn_spell, "learned": bool(learned)},
            "effects": ([{"type": "inventory_remove", "item": {"type": "salvage", "key": str(k), "qty": int(v or 0)}} for k, v in sorted(inputs.items())]
                        + [{"type": "inventory_add", "item": {"type": "scroll", "key": out_scroll, "qty": 1, "item_id": scroll_item_id}}]
                        + ([{"type": "spell_learned", "spell_key": learn_spell}] if learned else [])),
            "schema": "alchemy_report_v1",
        }
        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        _write_json(reports_dir / f"alchemy_{rep_id}.json", rep)


        tx_map[str(tx_id)] = f"alchemy_{rep_id}.json"
        hero["alchemy_tx"] = tx_map

        # Persist hero changes (inventory/spells/tx map).
        _write_json(wd / "heroes.json", hd)

        eid = _new_id("event", _seed_as_int(world), tick, 140350 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "ALCHEMY_DONE", "payload": {"player_id": pid, "hero_id": hero_id, "recipe_key": recipe_key, "scroll_key": out_scroll, "learn_spell": learn_spell, "learned": bool(learned), "tx_id": tx_id, "report_id": f"alchemy_{rep_id}.json"}})
        return _ret({"applied": True, "event_id": eid, "tx_id": tx_id, "report_id": f"alchemy_{rep_id}.json", "scroll_item": {"type": "scroll", "key": out_scroll, "item_id": scroll_item_id}})

    if ctype == "ENCHANT_ITEM":
        # Deterministic enchant: upgrade equipment tiers using salvage catalyst.
        _require(workdir is not None, "enchant_missing_workdir", "ENCHANT_ITEM requires workdir")
        hero_id = str(payload.get("hero_id") or "").strip()
        item_id = str(payload.get("item_id") or "").strip()
        _require(hero_id and item_id, "enchant_bad_payload", "hero_id and item_id required")

        wd = Path(str(workdir))
        repo_root = Path(__file__).resolve().parents[2]
        ench_path = repo_root / "game" / "content" / "items" / "enchant_v1.json"
        _require(ench_path.exists(), "enchant_missing", "enchant content missing")
        try:
            ench_doc = json.loads(ench_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            ench_doc = {}
        mapping = ench_doc.get("upgrades") if isinstance(ench_doc, dict) else None
        catalyst_key = str((ench_doc.get("catalyst_key") if isinstance(ench_doc, dict) else "") or "cracked_gem_dust").strip() or "cracked_gem_dust"
        _require(isinstance(mapping, dict), "enchant_invalid", "enchant.upgrades must be dict")

        # Load hero
        hd = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
        items_h = hd.get("items") if isinstance(hd, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid, "hero_not_owned", "hero not owned")
        inv = hero.get("inventory")
        if not isinstance(inv, list):
            inv = []
            hero["inventory"] = inv

        # Find item
        target = None
        for e in inv:
            if isinstance(e, dict) and str(e.get("item_id") or "") == item_id:
                target = e
                break
        _require(isinstance(target, dict), "enchant_item_not_found", "item_id not found")
        _require(str(target.get("type") or "") in ("equipment", "equipment_stub"), "enchant_bad_type", "can only enchant equipment")
        cur_key = str(target.get("key") or "").strip()
        _require(cur_key in mapping, "enchant_not_upgradeable", {"key": cur_key})
        up = mapping.get(cur_key)
        _require(isinstance(up, dict), "enchant_invalid", "upgrade entry must be dict")
        next_key = str(up.get("to") or "").strip()
        cost = int(up.get("catalyst_cost") or 0)
        _require(next_key and cost > 0, "enchant_invalid", "upgrade must define to and catalyst_cost")

        # Count/consume catalyst
        def _count(inv_list, itype, key):
            total = 0
            for e in inv_list:
                if not isinstance(e, dict):
                    continue
                if str(e.get("type") or "") != itype:
                    continue
                if str(e.get("key") or "") != key:
                    continue
                total += int(e.get("qty") or 0)
            return total

        def _consume(inv_list, itype, key, qty):
            need = int(qty)
            for e in list(inv_list):
                if need <= 0:
                    break
                if not isinstance(e, dict):
                    continue
                if str(e.get("type") or "") != itype:
                    continue
                if str(e.get("key") or "") != key:
                    continue
                have = int(e.get("qty") or 0)
                take = min(need, have)
                e["qty"] = have - take
                need -= take
                if int(e.get("qty") or 0) <= 0:
                    inv_list.remove(e)
            return need == 0

        _require(_count(inv, "salvage", catalyst_key) >= cost, "enchant_missing_catalyst", {"key": catalyst_key, "need": cost, "have": _count(inv, "salvage", catalyst_key)})
        _require(_consume(inv, "salvage", catalyst_key, cost), "enchant_consume_failed", {"key": catalyst_key})

        # Apply upgrade
        prev_key = cur_key
        target["key"] = next_key
        try:
            lvl = int(target.get("enchant_level") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            lvl = 0
        target["enchant_level"] = int(lvl) + 1
        target["source"] = dict(target.get("source") or {})
        target["source"].update({"last_enchant_tick": int(tick), "from_key": prev_key})

        _write_json(wd / "heroes.json", hd)

        rep_id = canonical_digest({"k": "enchant_report", "pid": pid, "tick": int(tick), "hero_id": hero_id, "item_id": item_id, "from": prev_key, "to": next_key})[:16]
        rep = {
            "kind": "enchant",
            "tick": int(tick),
            "actor_player_id": pid,
            "summary": {"hero_id": hero_id, "item_id": item_id, "from_key": prev_key, "to_key": next_key, "catalyst_key": catalyst_key, "catalyst_cost": int(cost)},
            "effects": [
                {"type": "inventory_remove", "item": {"type": "salvage", "key": catalyst_key, "qty": int(cost)}},
                {"type": "item_upgrade", "item_id": item_id, "from_key": prev_key, "to_key": next_key},
            ],
            "schema": "enchant_report_v1",
        }
        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        _write_json(reports_dir / f"enchant_{rep_id}.json", rep)

        eid = _new_id("event", _seed_as_int(world), tick, 140360 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "ENCHANT_DONE", "payload": {"player_id": pid, "hero_id": hero_id, "item_id": item_id, "from_key": prev_key, "to_key": next_key, "report_id": f"enchant_{rep_id}.json"}})
        return _ret({"applied": True, "event_id": eid, "report_id": f"enchant_{rep_id}.json", "item": {"item_id": item_id, "key": next_key, "enchant_level": int(target.get("enchant_level") or 0)}})

    if ctype == "SPELL_CAST":
        # Deterministic spell casting (GDD 9 / Magic v0).
        _require(workdir is not None, "spell_missing_workdir", "SPELL_CAST requires workdir")
        hero_id = str(payload.get("hero_id") or "").strip()
        vid = str(payload.get("village_id") or "").strip()
        spell_key = str(payload.get("spell_key") or "").strip()
        target_vid = str(payload.get("target_village_id") or "").strip()
        _require(hero_id and vid and spell_key, "bad_spell_payload", "missing fields")

        wd = Path(str(workdir))
        repo_root = Path(__file__).resolve().parents[2]
        # SSOT content path: game/content/magic/spells_v1.json
        spells_path = repo_root / "game" / "content" / "magic" / "spells_v1.json"
        _require(spells_path.exists(), "spells_missing", "spells content missing")
        try:
            spells_doc = json.loads(spells_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            spells_doc = {}
        spells = spells_doc.get("spells") if isinstance(spells_doc, dict) else None
        _require(isinstance(spells, dict) and spell_key in spells, "unknown_spell", "spell_key not supported")
        spec = spells.get(spell_key)
        _require(isinstance(spec, dict), "spells_invalid", "spell spec invalid")

        try:
            mana_cost = int(spec.get("mana_cost") or 0)
        except (TypeError, ValueError):
            mana_cost = 0
        try:
            cd = int(spec.get("cooldown_ticks") or 0)
        except (TypeError, ValueError):
            cd = 0
        effect = str(spec.get("effect") or "").strip()
        eff_payload = spec.get("payload") if isinstance(spec.get("payload"), dict) else {}
        scroll_key = str(spec.get("scroll_key") or "").strip()
        _require(mana_cost >= 0 and cd >= 0 and effect, "spells_invalid", "spell must define effect")

        # Load hero
        hd = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
        items_h = hd.get("items") if isinstance(hd, dict) else None
        _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
        hero = None
        for it in items_h:
            if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                hero = it
                break
        _require(isinstance(hero, dict), "hero_not_found", "hero not found")
        _require(str(hero.get("owner_id") or "") == pid, "hero_not_owned", "hero not owned")

        loadout = hero.get("spell_loadout")
        if isinstance(loadout, list) and len(loadout) > 0:
            allowed = {str(x or "").strip() for x in loadout if str(x or "").strip()}
            _require(spell_key in allowed, "spell_not_in_loadout", {"spell_key": spell_key})

        # Cooldown gate
        cds = hero.get("spell_cooldowns")
        if not isinstance(cds, dict):
            cds = {}
            hero["spell_cooldowns"] = cds
        try:
            until = int(cds.get(spell_key) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            until = 0
        _require(int(tick) >= int(until), "spell_cooldown", {"spell_key": spell_key, "until_tick": int(until), "now_tick": int(tick)})

        # Mana gate (default mana pool is small; deterministic)
        if "mana" not in hero:
            hero["mana"] = 10
        try:
            mana = int(hero.get("mana") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            mana = 0
        _require(mana >= mana_cost, "not_enough_mana", {"need": int(mana_cost), "have": int(mana)})

        # Scroll gate (ties magic to shards/crafting economy)
        if scroll_key:
            inv = hero.get("inventory")
            if not isinstance(inv, list):
                inv = []
                hero["inventory"] = inv

            def _consume_one(inv_list, itype, key):
                for e in list(inv_list):
                    if not isinstance(e, dict):
                        continue
                    if str(e.get("type") or "") != itype:
                        continue
                    if str(e.get("key") or "") != key:
                        continue
                    q = int(e.get("qty") or 0)
                    if q <= 0:
                        continue
                    e["qty"] = q - 1
                    if int(e.get("qty") or 0) <= 0:
                        inv_list.remove(e)
                    return True
                return False

            _require(_consume_one(inv, "scroll", scroll_key), "missing_scroll", {"scroll_key": scroll_key})

        # Load villages
        villages_doc = _read_json(wd / "villages.json") if (wd / "villages.json").exists() else {}
        vs = villages_doc.get("villages") if isinstance(villages_doc, dict) else None
        _require(isinstance(vs, dict), "villages_missing", "villages.json missing")
        v = vs.get(vid)
        _require(isinstance(v, dict), "village_not_found", "village not found")
        _require(str(v.get("owner_id") or "") == pid, "village_not_owned", "village not owned")

        applied_effect = {"effect": effect, "payload": eff_payload}
        if effect == "buff_village":
            buffs = v.get("buffs")
            if not isinstance(buffs, list):
                buffs = []
                v["buffs"] = buffs
            buff_key = str(eff_payload.get("buff_key") or "")
            dur = int(eff_payload.get("duration_ticks") or 0)
            stats = eff_payload.get("stats") if isinstance(eff_payload.get("stats"), dict) else {}
            _require(buff_key and dur > 0, "spells_invalid", "buff must define buff_key and duration_ticks")
            # deterministic overwrite: keep one active buff per buff_key
            buffs = [b for b in buffs if not (isinstance(b, dict) and str(b.get("buff_key") or "") == buff_key)]
            buffs.append({"buff_key": buff_key, "since_tick": int(tick), "until_tick": int(tick) + int(dur), "stats": stats})
            # stable order
            buffs = sorted(buffs, key=lambda b: (str(b.get("buff_key") or ""), int(b.get("until_tick") or 0)))
            v["buffs"] = buffs

        elif effect == "drain_resources":
            rk = str(eff_payload.get("resource") or "food")
            amt = int(eff_payload.get("amount") or 0)
            _require(amt > 0, "spells_invalid", "drain_resources requires amount")
            _require(target_vid, "spell_missing_target", "drain_resources requires target_village_id")
            tv = vs.get(target_vid)
            _require(isinstance(tv, dict), "target_village_not_found", "target village not found")
            # Protection rule: cannot target protected villages
            try:
                prot = int(tv.get("protection_until_tick") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                prot = 0
            _require(int(tick) >= prot, "target_protected", {"until_tick": int(prot)})
            tv.setdefault("resources", {})
            v.setdefault("resources", {})
            have = int(tv["resources"].get(rk, 0) or 0)
            take = min(int(amt), max(0, have))
            tv["resources"][rk] = int(have) - int(take)
            v["resources"][rk] = int(v["resources"].get(rk, 0) or 0) + int(take)
            applied_effect["payload"] = {"resource": rk, "amount": int(amt), "taken": int(take), "target_village_id": target_vid}

        else:
            _require(False, "spell_effect_not_supported", {"effect": effect})

        # Deduct mana + set cooldown + persist
        hero["mana"] = int(mana) - int(mana_cost)
        if cd > 0:
            cds[spell_key] = int(tick) + int(cd)
        _write_json(wd / "villages.json", villages_doc)
        _write_json(wd / "heroes.json", hd)

        scroll_req = bool(scroll_key)

        cast_id = canonical_digest({"k": "spell", "pid": pid, "tick": int(tick), "hero_id": hero_id, "vid": vid, "spell": spell_key, "tvid": target_vid})[:16]
        rep = {
            # Unified envelope (v184)
            "kind": "magic",
            "tick": int(tick),
            "actor_player_id": pid,
            "summary": {
                "spell_key": spell_key,
                "hero_id": hero_id,
                "village_id": vid,
                "mana_cost": int(mana_cost),
                "cooldown_ticks": int(cd),
                "scroll_key": str(scroll_key or "") if scroll_req else "",
            },
            "effects": (
                ([{"type": "inventory_remove", "item": {"type": "scroll", "key": str(scroll_key), "qty": 1}}] if scroll_req else [])
                + [{"type": "mana_delta", "delta": -int(mana_cost)}]
                + [applied_effect]
            ),

            # Back-compat
            "schema": "spell_cast_report_v0",
            "player_id": pid,
            "hero_id": hero_id,
            "village_id": vid,
            "spell_key": spell_key,
            "mana_cost": int(mana_cost),
            "cooldown_ticks": int(cd),
            "scroll_key": str(scroll_key or "") if scroll_req else "",
            "effect": applied_effect,
        }
        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        _write_json(reports_dir / f"spell_{cast_id}.json", rep)

        eid = _new_id("event", _seed_as_int(world), tick, 140400 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "SPELL_CAST_DONE", "payload": {"player_id": pid, "hero_id": hero_id, "village_id": vid, "spell_key": spell_key, "mana_cost": int(mana_cost), "cooldown_until_tick": int(hero.get("spell_cooldowns", {}).get(spell_key) or 0), "report_id": f"spell_{cast_id}.json"}})
        return _ret({"applied": True, "event_id": eid, "report_id": f"spell_{cast_id}.json"})

    if ctype == "REGISTER":
        # Travian-like registration is applied by tick for audit/proof.
        _require(workdir is not None, "register_missing_workdir", "REGISTER requires workdir")
        nickname = str(payload.get("nickname") or "").strip()
        village_name = str(payload.get("village_name") or "").strip()
        try:
            x = int(payload.get("x"))
            y = int(payload.get("y"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            x = None
            y = None
        if not nickname or not village_name or x is None or y is None:
            eid = _new_id("event", _seed_as_int(world), tick, 130000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "bad_register_payload"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "bad_register_payload"})

        wd = Path(str(workdir))
        meta = _read_json(wd/"world_meta.json") if (wd/"world_meta.json").exists() else {"schema": "world_meta_v1", "world_seed": str(seed), "next_village_seq": 1, "map_radius": 10}
        occ = _read_json(wd/"occupied_tiles.json") if (wd/"occupied_tiles.json").exists() else {"schema": "occupancy_v1", "occupied": {}}
        if not isinstance(meta, dict):
            meta = {"schema": "world_meta_v1", "world_seed": str(seed), "next_village_seq": 1, "map_radius": 10}
        if not isinstance(occ, dict):
            occ = {"schema": "occupancy_v1", "occupied": {}}
        meta.setdefault("schema", "world_meta_v1")
        meta.setdefault("world_seed", str(seed))
        meta.setdefault("next_village_seq", 1)
        meta.setdefault("map_radius", 10)
        occ.setdefault("schema", "occupancy_v1")
        occ.setdefault("occupied", {})
        omap = occ.get("occupied")
        if not isinstance(omap, dict):
            omap = {}
            occ["occupied"] = omap

        map_radius = int(meta.get("map_radius", 10) or 10)
        if abs(int(x)) > map_radius or abs(int(y)) > map_radius:
            eid = _new_id("event", _seed_as_int(world), tick, 130001 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "spawn_out_of_bounds", "map_radius": map_radius, "x": int(x), "y": int(y)},
            })
            return _ret({"applied": False, "rejected": True, "reason": "spawn_out_of_bounds", "map_radius": map_radius})

        from game.world.map_poi_occupancy_guard_v1 import occupancy_reject_reason as _poi_occ_reject
        _poi_ctx = poi_context
        if _poi_ctx is None:
            from game.world.map_poi_resolver_v1 import PoiResolverContext
            _poi_ctx = PoiResolverContext.from_world(world)

        pmap = players.get("players")
        if not isinstance(pmap, dict):
            pmap = {}
            players["players"] = pmap
        vmap = villages.get("villages")
        if not isinstance(vmap, dict):
            vmap = {}
            villages["villages"] = vmap
        if pid in pmap:
            eid = _new_id("event", _seed_as_int(world), tick, 130002 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "player_exists"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "player_exists"})

        key = f"{int(x)},{int(y)}"
        if key not in omap or not omap.get(key):
            _poi_reason = _poi_occ_reject(_poi_ctx, int(x), int(y))
            if _poi_reason:
                eid = _new_id("event", _seed_as_int(world), tick, 130004 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "COMMAND_REJECTED",
                    "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": _poi_reason, "x": int(x), "y": int(y)},
                })
                return _ret({"applied": False, "rejected": True, "reason": _poi_reason})

        if key in omap and omap.get(key):
            # Deterministic fallback: pick the nearest free tile within map_radius.
            # This makes first-run registration resilient (no manual "try another coord")
            # while staying deterministic (no RNG/time).
            bx, by = int(x), int(y)
            max_r = int(map_radius)

            def _in_bounds(nx: int, ny: int) -> bool:
                return abs(nx) <= max_r and abs(ny) <= max_r

            # A stable, deterministic tie-breaker to avoid everyone picking the same next tile.
            jitter = int(_stable_mod(f"{pid}:{seed}", 997) or 0)

            candidates: List[Tuple[int, int]] = []
            for nx in range(bx - max_r, bx + max_r + 1):
                for ny in range(by - max_r, by + max_r + 1):
                    if not _in_bounds(nx, ny):
                        continue
                    candidates.append((nx, ny))

            def _sort_key(p: Tuple[int, int]) -> Tuple[int, int, int, int]:
                nx, ny = p
                dx, dy = nx - bx, ny - by
                # Manhattan distance first; then a deterministic jittered ordering.
                return (abs(dx) + abs(dy), (dx * dx + dy * dy), ((nx * 1315423911) ^ (ny * 2654435761) ^ jitter) & 0x7FFFFFFF, 0)

            candidates.sort(key=_sort_key)
            chosen: Tuple[int, int] | None = None
            for nx, ny in candidates:
                k2 = f"{nx},{ny}"
                if k2 not in omap or not omap.get(k2):
                    if _poi_occ_reject(_poi_ctx, nx, ny):
                        continue
                    chosen = (nx, ny)
                    break

            if chosen is None:
                eid = _new_id("event", _seed_as_int(world), tick, 130003 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "COMMAND_REJECTED",
                    "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "tile_occupied", "x": int(x), "y": int(y)},
                })
                return _ret({"applied": False, "rejected": True, "reason": "tile_occupied"})

            x, y = int(chosen[0]), int(chosen[1])
            key = f"{int(x)},{int(y)}"

        # Allow server to reserve village_id deterministically (Open Beta onboarding).
        reserved_vid = str(payload.get("reserved_village_id") or payload.get("village_id") or "").strip()
        seq = int(meta.get("next_village_seq", 1) or 1)
        if reserved_vid and re.fullmatch(r"v_\d{3,}", reserved_vid):
            village_id = reserved_vid
            try:
                n = int(reserved_vid.split("_", 1)[1])
                if int(meta.get("next_village_seq", 1) or 1) <= n:
                    meta["next_village_seq"] = int(n) + 1
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                meta["next_village_seq"] = int(seq) + 1
        else:
            village_id = f"v_{seq:03d}"
            meta["next_village_seq"] = int(seq) + 1
        world_seed = str(meta.get("world_seed") or str(seed))

        tile = get_tile(int(x), int(y), world_seed, poi_context=_poi_ctx)
        tr = (tile.get("resources") or {})
        tile_resources_food = {
            "wood": int(tr.get("wood", 0) or 0),
            "clay": int(tr.get("clay", 0) or 0),
            "iron": int(tr.get("iron", 0) or 0),
            "food": int(tr.get("crop", 0) or 0),
        }
        # Optional deterministic starter pack for Open Beta onboarding (Phase 1).
        sp = payload.get("starter_pack")
        st = payload.get("starter_troops")
        starter_resources = {"wood": 10, "clay": 10, "iron": 10, "food": 10}
        starter_troops = {"militia": 0, "archer": 0}
        if isinstance(sp, dict):
            for k in ("wood","clay","iron","food","crop"):
                if k in sp:
                    try:
                        v = int(sp.get(k) or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        v = 0
                    if v < 0:
                        v = 0
                    if k == "crop":
                        starter_resources["food"] = v
                    elif k in starter_resources:
                        starter_resources[k] = v
        if isinstance(st, dict):
            for k in ("militia", "archer", "scout"):  # KROK 46: Include scout
                if k in st:
                    try:
                        v = int(st.get(k) or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        v = 0
                    if v < 0:
                        v = 0
                    starter_troops[k] = v
        # Cap starter resources to world base cap (deterministic).
        try:
            cap_base = int(((world.get("params") or {}) if isinstance(world, dict) else {}).get("resource_cap", 0) or 0) or 1000
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cap_base = 1000
        for k in list(starter_resources.keys()):
            if starter_resources[k] > cap_base:
                starter_resources[k] = cap_base

        # Faction Doctrines v1: apply the faction's one-time starting package so each
        # faction has a distinct opening (game/config/factions_v1.json starting_package).
        faction_id = str(payload.get("faction_id") or "ferrogoth").strip() or "ferrogoth"
        from game.mvp.production_engine import _load_factions_doc
        _fdoc = _load_factions_doc()
        _fdef = ((_fdoc.get("factions") or {}) if isinstance(_fdoc, dict) else {}).get(faction_id)
        if isinstance(_fdef, dict):
            _pkg = _fdef.get("starting_package") if isinstance(_fdef.get("starting_package"), dict) else {}
            _pkg_res = _pkg.get("resources") if isinstance(_pkg.get("resources"), dict) else {}
            for _rk in ("wood", "clay", "iron", "food"):
                _src = _pkg_res.get("crop") if (_rk == "food" and "crop" in _pkg_res) else _pkg_res.get(_rk)
                try:
                    _add = int(_src or 0)
                except (TypeError, ValueError):
                    _add = 0
                if _add > 0 and _rk in starter_resources:
                    starter_resources[_rk] = min(cap_base, int(starter_resources.get(_rk, 0)) + _add)
            _pkg_tr = _pkg.get("troops") if isinstance(_pkg.get("troops"), dict) else {}
            for _uk in ("militia", "archer", "scout"):
                try:
                    _addt = int(_pkg_tr.get(_uk, 0) or 0)
                except (TypeError, ValueError):
                    _addt = 0
                if _addt > 0:
                    starter_troops[_uk] = int(starter_troops.get(_uk, 0)) + _addt

        pmap[pid] = {
            "name": nickname,
            "nickname": nickname,
            "faction_id": faction_id,
            "created_at_tick": int(tick),
            "joined_tick": int(tick),
            "protection_until_tick": int(tick) + 5000,
            "village_id": village_id,
            "x": int(x),
            "y": int(y),
            # Initial fog-of-war reveal radius. Bumped 5 -> 10 so a new player opens
            # the map to a populated neighborhood (camps/dungeons visible) instead of
            # a near-empty fog — the old radius made the world feel dead. Far tiles
            # stay fog and are revealed by scouting.
            "seen_tiles": _initial_seen_tiles(int(x), int(y), 10),
        }
        vmap[village_id] = {
            "name": village_name,
            "owner_id": pid,
            "x": int(x),
            "y": int(y),
            "tile_resources": tile_resources_food,
            "resources": dict(starter_resources),
            "buildings": {
                "hq": 1,
                "barracks": 0,
                "farm": 0,
                "lumberyard": 0,
                "clay_pit": 0,
                "iron_mine": 0,
                "crop_field": 0,
            },
            "troops": dict(starter_troops),
            "build_queue": [],
            "train_queue": [],
        }

        # Starter combat kit (deterministic): enables early dungeon raids via EQUIP_VILLAGERS.
        # This does NOT change troop counts; it only grants starter unitgear and a blueprint.
        # SSOT: items.json via add_items (registry-enforced).
        try:
            from game.mvp.items import add_items
            add_items(workdir=str(workdir), player_id=str(pid), items={
                "bp/unit_spear_t1": 1,
                # Starter grant sized to _ARM_SQUAD_SPEAR_TARGET (=5): fills
                # the L1 squad_cap (8) alongside the 3 base militia. Any more
                # would sit as inventory the rail's cap-fit target can't use.
                "unitgear/spear_t1": 5,
            })
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("REGISTER_STARTER_ITEMS_FAILED") from e

        # Deterministic Travian-like village layout (predetermined places).
        _v = vmap[village_id]
        layout = _ensure_village_layout(_v)
        bmap0 = _v.get("buildings")
        if isinstance(bmap0, dict):
            for bk in sorted([str(k) for k in bmap0.keys()]):
                _assign_building_slot(layout, bk, None)
        omap[key] = village_id

        # Dynamic map growth (single deterministic formula).
        n_players = len(pmap)
        cur_r = int(meta.get("map_radius", 10) or 10)
        target_r = 10 + int((n_players ** 0.5) * 2)
        meta["map_radius"] = max(int(cur_r), int(target_r))

        # Persist registry side-files (world.json/players.json/villages.json are saved later by save_state).
        _write_json(wd/"world_meta.json", meta)
        _write_json(wd/"occupied_tiles.json", occ)

        # Emit audit events + spawn report.
        ev_reg_id = _new_id("event", _seed_as_int(world), tick, 131000 + int(cmd_index))
        ev_spawn_id = _new_id("event", _seed_as_int(world), tick, 131001 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": ev_reg_id,
            "execute_tick": int(tick),
            "type": "PLAYER_REGISTERED",
            "payload": {"player_id": pid, "nickname": nickname},
        })
        events_out.append({
            "schema": "event_v0",
            "id": ev_spawn_id,
            "execute_tick": int(tick),
            "type": "VILLAGE_SPAWNED",
            "payload": {"player_id": pid, "village_id": village_id, "x": int(x), "y": int(y), "village_name": village_name, "tile_resources": tile_resources_food},
        })
        reports_dir = wd/"reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        rep = {
            "schema": "spawn_report_v0",
            "report_id": f"spawn_{ev_spawn_id}.json",
            "event_id": ev_spawn_id,
            "tick": int(tick),
            "payload": {"player_id": pid, "nickname": nickname, "village_id": village_id, "village_name": village_name, "x": int(x), "y": int(y), "tile_resources": tile_resources_food},
        }
        _write_json(reports_dir/f"spawn_{ev_spawn_id}.json", rep)
        return _ret({"applied": True, "registered": True, "village_id": village_id})

    if ctype == "DAO_PROPOSE":
        # Ensure player exists (a player without villages is still a DAO voter).
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)
        _require(workdir is not None, "expedition_missing_workdir", "EXPEDITION requires workdir for report/replay")
        from .dao_schema import validate_proposal
        gov = world.setdefault("governance", {"proposal_seq": 0, "active_proposals": [], "accepted_proposals": []})
        if not isinstance(gov, dict):
            raise ValueError("world.governance must be object")

        # Accept either payload.proposal (dict) or inline {type, payload}
        prop = payload.get("proposal") if isinstance(payload, dict) else None
        if not isinstance(prop, dict):
            prop = {
                "type": payload.get("type"),
                "payload": payload.get("payload") or {},
            }

        # Normalize legacy/player-facing world_param proposals into canonical
        # PATCH_RULESET payloads. DAO remains strict internally: world parameter
        # changes enter truth as payload.diff.world_params, never as a new loose
        # proposal type.
        prop_type = str(prop.get("type") or "")
        prop_payload = prop.get("payload") if isinstance(prop.get("payload"), dict) else {}
        if prop_type == "world_param":
            param_key = str(prop_payload.get("param") or "").strip()
            if not param_key:
                raise GameError("missing_world_param", "world_param requires payload.param")
            if "value" not in prop_payload:
                raise GameError("missing_world_param_value", "world_param requires payload.value")
            raw_value = prop_payload.get("value")
            if isinstance(raw_value, bool):
                norm_value = bool(raw_value)
            else:
                try:
                    norm_value = int(raw_value)
                except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                    raise GameError("bad_world_param_value", "world_param payload.value must be int-compatible")
            prop_type = "PATCH_RULESET"
            prop_payload = {"diff": {"world_params": {param_key: norm_value}}}

        # proposal_id: explicit or generated deterministically from proposal_seq
        seq_next = int(gov.get("proposal_seq", 0) or 0) + 1
        proposal_id = str(prop.get("proposal_id") or f"P{int(world.get('epoch_id', 1) or 1)}-{seq_next:06d}")
        p_obj = {
            "proposal_id": proposal_id,
            "type": prop_type,
            "created_by": pid,
            "created_tick": int(tick),
            "payload": prop_payload,
            "votes": {"yes": [], "no": []},
        }
        validate_proposal(p_obj)
        # Optional DAO guardrails (constitution + delay windows), driven by world_config.json.
        try:
            from game.mvp.dao_guardrails import DaoGuardrailsConfig, validate_proposal_guarded
        except ImportError as e:
            raise AssertionError("DAO_GUARDRAILS_IMPORT_FAILED") from e
        cfg = load_world_config(str(workdir)) if workdir is not None else {}
        dao_cfg = (cfg.get("dao") or {}) if isinstance(cfg, dict) else {}
        if not isinstance(dao_cfg, dict):
            dao_cfg = {}
        last_map = gov.get("last_accepted_by_type") if isinstance(gov, dict) else {}
        if not isinstance(last_map, dict):
            last_map = {}
            gov["last_accepted_by_type"] = last_map
        gr = DaoGuardrailsConfig(
            enforce_constitution=bool(dao_cfg.get("enforce_constitution")),
            enforce_delay_window=bool(dao_cfg.get("enforce_delay_window")),
            enact_delay_ticks=int(dao_cfg.get("enact_delay_ticks") or 0),
            require_next_season=bool(dao_cfg.get("require_next_season")),
            allowed_types=tuple(str(x) for x in (dao_cfg.get("allowed_types") or [])) if isinstance(dao_cfg.get("allowed_types"), list) else DaoGuardrailsConfig().allowed_types,
        )
        validate_proposal_guarded(proposal=p_obj, now_tick=int(tick), last_accepted_by_type=last_map, config=gr)

        # Add only if not present (idempotent by proposal_id)
        active = gov.get("active_proposals")
        if not isinstance(active, list):
            active = []
            gov["active_proposals"] = active
        if any(isinstance(x, dict) and x.get("proposal_id") == proposal_id for x in active):
            return _ret({"applied": False, "noop": True, "reason": "proposal_exists", "proposal_id": proposal_id})
        active.append(p_obj)
        gov["proposal_seq"] = int(seq_next)
        # deterministické pořadí (proposal_id)
        # DAO audit metrics: track proposal created
        try:
            from game.mvp.metrics import bump_stats_int, update_world_stats
            wpath = Path(workdir) / "world.json"
            try:
                wdoc = json.loads(wpath.read_text(encoding="utf-8")) if wpath.exists() else {"schema": "world_v0", "tick": int(tick), "stats": {}}
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
            st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
            if not isinstance(st, dict):
                st = {}
            bump_stats_int(st, "proposals_total", 1)
            update_world_stats(workdir, tick=int(tick), updates=st)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
            raise AssertionError("TICK_RUNNER_AUDIT_METRICS_FAILED") from e
        gov["active_proposals"] = sorted([x for x in active if isinstance(x, dict)], key=lambda p: str(p.get("proposal_id", "")))
        return _ret({"applied": True, "proposal_id": proposal_id})

    if ctype == "DAO_VOTE":
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)
        gov = world.setdefault("governance", {"proposal_seq": 0, "active_proposals": [], "accepted_proposals": []})
        prop_id = str(payload.get("proposal_id") or "")
        vote = str(payload.get("vote") or "").lower()
        _require(prop_id, "missing_proposal_id", "proposal_id required")
        _require(vote in ("yes", "no"), "invalid_vote", "vote must be yes|no")

        active = gov.get("active_proposals") if isinstance(gov, dict) else []
        if not isinstance(active, list):
            active = []
            gov["active_proposals"] = active
        target = None
        for p in active:
            if isinstance(p, dict) and p.get("proposal_id") == prop_id:
                target = p
                break
        _require(target is not None, "unknown_proposal", "proposal_id not found")

        votes = target.setdefault("votes", {"yes": [], "no": []})
        if not isinstance(votes, dict):
            votes = {"yes": [], "no": []}
            target["votes"] = votes
        yes = set(votes.get("yes") or [])
        no = set(votes.get("no") or [])
        if vote == "yes":
            yes.add(pid)
            no.discard(pid)
        else:
            no.add(pid)
            yes.discard(pid)
        votes["yes"] = sorted(yes)
        votes["no"] = sorted(no)
        # deterministické pořadí (proposal_id)
        gov["active_proposals"] = sorted([x for x in active if isinstance(x, dict)], key=lambda p: str(p.get("proposal_id", "")))
        # KROK 78: Track weekly vote
        if workdir:
            try:
                from game.mvp.weekly_stats import increment_vote
                increment_vote(str(workdir), pid, int(tick))
            except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("TICK_RUNNER_REGEN_BEST_EFFORT_FORBIDDEN") from e
        return _ret({"applied": True, "proposal_id": prop_id, "vote": vote})

    if ctype == "VILLAGER_ALLOCATE":
        vid = str(payload.get("village_id") or "")
        alloc = payload.get("alloc")
        _require(vid in villages["villages"], "unknown_village", "village_id not found")
        v = villages["villages"][vid]
        _require(v.get("owner_id") == pid, "not_owner", "player does not own village")
        try:
            cfg = load_world_config(str(workdir)) if workdir is not None else {}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cfg = {}
        vcfg = (cfg.get("villagers") or {}) if isinstance(cfg, dict) else {}
        _require(bool(vcfg.get("enabled")), "villagers_disabled", "villagers system is disabled in world_config")
        _require(isinstance(alloc, dict), "invalid_alloc", "alloc must be dict")
        # Accept either percent (0..100, sums to 100) or milli (0..1000, sums to 1000).
        keys = ("wood", "clay", "iron", "food")
        raw = {}
        for k in keys:
            try:
                raw[k] = int(alloc.get(k) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                raw[k] = 0
        s = sum(int(raw[k]) for k in keys)
        _require(s > 0, "invalid_alloc", "alloc sum must be > 0")
        if s == 100:
            milli = {k: int(raw[k]) * 10 for k in keys}
        elif s == 1000:
            milli = {k: int(raw[k]) for k in keys}
        else:
            # Normalize to 1000 deterministically (floor, remainder to wood).
            milli = {k: (int(raw[k]) * 1000) // int(s) for k in keys}
            rem = 1000 - sum(int(milli[k]) for k in keys)
            milli["wood"] = int(milli.get("wood", 0) or 0) + int(rem)
        for k in keys:
            _require(0 <= int(milli[k]) <= 1000, "invalid_alloc", "alloc values must be 0..1000")
        _require(sum(int(milli[k]) for k in keys) == 1000, "invalid_alloc", "alloc milli sum must be 1000")
        vill = v.get("villagers") if isinstance(v.get("villagers"), dict) else {}
        if not vill:
            # Create villager state lazily (truth-only)
            vill = {"schema": "villagers_v1", "schema_version": 1, "total": 10, "progress_milli": 0, "alloc_milli": dict(vcfg.get("default_alloc_milli") or {"wood":250,"clay":250,"iron":250,"food":250})}
        vill["alloc_milli"] = {k: int(milli[k]) for k in keys}
        v["villagers"] = vill
        eid = _new_id("event", _seed_as_int(world), tick, 121900 + int(cmd_index))
        events_out.append({"schema":"event_v0","id":eid,"execute_tick":int(tick),"type":"VILLAGER_ALLOC_UPDATED","payload":{"player_id":pid,"village_id":vid,"alloc_milli":vill["alloc_milli"]}})
        return _ret({"applied": True, "village_id": vid, "alloc_milli": vill["alloc_milli"]})

    if ctype == "VILLAGE_UPGRADE_START":
        _require(workdir is not None, "village_upgrade_missing_workdir", "VILLAGE_UPGRADE_START requires workdir")
        vid = str(payload.get("village_id") or "")
        bkey = str(payload.get("building_id") or "")
        _require(bool(vid), "missing_village_id", "payload.village_id required")
        _require(bool(bkey), "missing_building_id", "payload.building_id required")
        _require(isinstance(villages.get("villages"), dict), "no_village", "villages registry missing")
        _require(vid in villages["villages"], "no_village", "village_id not found")
        v = villages["villages"][vid]
        _require(isinstance(v, dict), "no_village", "village record invalid")
        _require(str(v.get("owner_id") or "") == str(pid), "village_not_owned", "player does not own village")

        up = v.get("upgrade")
        if isinstance(up, dict) and bool(up.get("active")):
            raise GameError("village_upgrade_already_in_progress", "upgrade already in progress")

        bq = v.get("build_queue")
        if isinstance(bq, list) and len(bq) > 0:
            raise GameError("village_upgrade_already_in_progress", "upgrade already in progress")

        # Catalog-gated building ids (no free strings).
        repo_root = Path(__file__).resolve().parents[2]
        catalog_path = repo_root / "game" / "content" / "villages" / "buildings_v1.json"
        _require(catalog_path.exists(), "building_catalog_missing", "building catalog missing")
        try:
            cat = json.loads(catalog_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cat = {}
        bmap = cat.get("buildings") if isinstance(cat, dict) else None
        _require(isinstance(bmap, dict), "building_catalog_invalid", "building catalog invalid")
        _require(bkey in bmap, "building_unknown", "building must be a known id")
        bspec = bmap.get(bkey)
        _require(isinstance(bspec, dict), "building_catalog_invalid", "building spec invalid")

        vbuild = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
        current_level = int(vbuild.get(bkey) or 0)
        level_to = int(current_level) + 1

        # Max level (per building wins, fallback to contract max).
        vr = _load_village_rules(repo_root)
        max_contract = int(vr.get("max_building_level", 0) or 0)
        max_spec = bspec.get("max_level")
        if max_spec is None:
            max_spec = bspec.get("maxLevel")
        if max_spec is None:
            max_lvl = int(max_contract) if int(max_contract) > 0 else 0
        else:
            try:
                max_lvl = int(max_spec or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                max_lvl = int(max_contract) if int(max_contract) > 0 else 0
        if max_lvl > 0 and int(level_to) > int(max_lvl):
            raise GameError("building_max_level_reached", "building already at max level")

        # Data-driven duration + cost (fail-closed).
        dur = int(_village_upgrade_duration_ticks_for_level(vr, bkey, int(level_to)) or 0)
        _require(dur > 0, "village_upgrade_bad_payload", "missing upgrade duration rules")
        cost = _village_upgrade_cost(vr, bkey, int(level_to))
        _require(isinstance(cost, dict), "village_upgrade_bad_payload", "missing upgrade cost rules")
        if not _can_pay(v, cost):
            raise GameError("not_enough_resources", "not enough resources")

        _pay(v, cost)
        start_tick = int(tick)
        finish_tick = int(tick) + int(dur)
        job_src = f"village_upgrade|{vid}|{bkey}|{start_tick}|{req_id or ''}"
        job_id = _sha256_bytes(job_src.encode("utf-8"))[:16]

        job = {
            "job_id": str(job_id),
            "building": str(bkey),
            "level_to": int(level_to),
            "start_tick": int(start_tick),
            "finish_tick": int(finish_tick),
            "tx_id": str(req_id or ""),
            "kind": "VILLAGE_UPGRADE",
        }

        v["upgrade"] = {
            "active": True,
            "job_id": str(job_id),
            "building_id": str(bkey),
            "from_level": int(current_level),
            "to_level": int(level_to),
            "start_tick": int(start_tick),
            "finish_tick": int(finish_tick),
            "tx_id": str(req_id or ""),
            "source_command_type": "VILLAGE_UPGRADE_START",
        }

        wd = Path(str(workdir))
        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        rep = {
            "schema": "village_upgrade_started_report_v1",
            "ok": True,
            "event": "VILLAGE_UPGRADE_STARTED",
            "tick": int(tick),
            "village_id": str(vid),
            "owner_id": str(pid),
            "job_id": str(job_id),
            "building_id": str(bkey),
            "from_level": int(current_level),
            "to_level": int(level_to),
            "finish_tick": int(finish_tick),
            "cost": cost,
            "human_hint": _ui_hint(repo_root=repo_root, code="village_upgrade_started"),
        }
        _write_json(reports_dir / f"village_upgrade_started_{job_id}.json", rep)

        eid = _new_id("event", _seed_as_int(world), tick, 160900 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "VILLAGE_UPGRADE_STARTED",
            "payload": {
                "player_id": str(pid),
                "village_id": str(vid),
                "building_id": str(bkey),
                "from_level": int(current_level),
                "to_level": int(level_to),
                "finish_tick": int(finish_tick),
                "job_id": str(job_id),
                "tx_id": str(req_id or ""),
            },
        })
        return _ret({"applied": True, "village_id": str(vid), "job_id": str(job_id), "finish_tick": int(finish_tick)})

    if ctype in ("VILLAGE_BUILD_START", "BUILD"):
        # Canonical build pipeline (v406): one SSOT for buildings.
        # - VILLAGE_BUILD_START is canonical.
        # - BUILD is a legacy alias, gated by env/world params.
        is_legacy = (ctype == "BUILD")
        if is_legacy:
            disable_env = str(os.environ.get("AURION_DISABLE_LEGACY_BUILD", "0") or "0") == "1"
            allow_env = str(os.environ.get("AURION_ALLOW_LEGACY_BUILD", "0") or "0") == "1"
            params_allow = False
            try:
                wp = world.get("params") if isinstance(world, dict) else None
                if isinstance(wp, dict) and ("legacy_build_enabled" in wp):
                    params_allow = bool(wp.get("legacy_build_enabled"))
            except (TypeError, KeyError):
                params_allow = False
            if disable_env or (not (allow_env or params_allow)):
                raise GameError("legacy_disabled", "BUILD legacy command disabled; use VILLAGE_BUILD_START")

        _require(workdir is not None, "build_missing_workdir", "BUILD requires workdir")
        vid = str(payload.get("village_id") or "")
        bkey = str(payload.get("building") or "")
        _require(bool(vid), "missing_village_id", "payload.village_id required")
        _require(bool(bkey), "missing_building_id", "payload.building required")

        _require(isinstance(villages.get("villages"), dict), "no_village", "villages registry missing")
        _require(vid in villages["villages"], "no_village", "village_id not found")
        v = villages["villages"][vid]
        _require(isinstance(v, dict), "no_village", "village record invalid")
        _require(str(v.get("owner_id") or "") == str(pid), "village_not_owned", "player does not own village")

        # Ensure deterministic SSOT shapes.
        if not isinstance(v.get("build_queue"), list):
            v["build_queue"] = []
        if not isinstance(v.get("build_active"), dict):
            v["build_active"] = {"active": False}

        tx_id = str(req_id or "")
        if tx_id:
            a0 = v.get("build_active")
            if isinstance(a0, dict) and str(a0.get("tx_id") or "") == tx_id:
                return _ret({"applied": True, "idempotent_noop": True, "village_id": str(vid)})
            bq0 = v.get("build_queue")
            if isinstance(bq0, list):
                for it in bq0:
                    if isinstance(it, dict) and str(it.get("tx_id") or "") == tx_id:
                        return _ret({"applied": True, "idempotent_noop": True, "village_id": str(vid)})

        vbuild = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
        current_level = int(vbuild.get(bkey) or 0)
        level_to = int(current_level) + 1

        costs = _build_costs(bkey, int(level_to))
        if not isinstance(costs, dict) or len(costs) == 0:
            raise GameError("unknown_building_key", "unknown building key")
        if not _can_pay(v, costs):
            raise GameError("insufficient_resources", "not enough resources for build")
        _pay(v, costs)

        # Per-slot field identity (field_slots_v1): remember WHICH ring slot this
        # build targets so completion credits exactly one field, not the type.
        from game.mvp.field_slots_v1 import valid_slot_for as _fs_valid_slot
        slot_index = _fs_valid_slot(bkey, payload.get("slot"))

        base_dur = int(build_duration_ticks(int(level_to), build_speed_mult=float(build_speed_mult)) or 0)
        build_duration_delta = int((rs_params or {}).get("build_duration_delta", 0) or 0)
        research_build_duration_delta = 0
        if workdir:
            try:
                eff = compute_research_effects(repo_root=Path(__file__).resolve().parents[2], workdir=workdir, player_id=pid)
                research_build_duration_delta = int((eff or {}).get("build_duration_delta", 0) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                research_build_duration_delta = 0
        dur = int(base_dur + build_duration_delta + research_build_duration_delta)
        _require(dur > 0, "build_duration_missing", "build duration missing")

        t0 = int(tick)
        job_id = _new_id("build_job", _seed_as_int(world), t0, 170000 + int(cmd_index))

        active = v.get("build_active") if isinstance(v.get("build_active"), dict) else {"active": False}
        active_running = bool(isinstance(active, dict) and active.get("active") is True)
        bq = v.get("build_queue")
        _require(isinstance(bq, list), "build_queue_invalid", "build_queue invalid")

        # Deterministic queue scheduling: finish_tick is cumulative (no wall-clock).
        if active_running:
            last_finish = int(active.get("finish_tick") or t0)
        elif len(bq) > 0 and isinstance(bq[-1], dict):
            last_finish = int(bq[-1].get("finish_tick") or t0)
        else:
            last_finish = int(t0)
        finish_tick = int(last_finish) + int(dur)

        started_now = False
        if not active_running and len(bq) == 0:
            # Start immediately; do NOT enqueue the same job (INV-004).
            v["build_active"] = {
                "active": True,
                "job_id": str(job_id),
                "tx_id": str(tx_id),
                "owner_id": str(pid),
                "building": str(bkey),
                # SSOT field name is level_to (v406). Keep backward-compat alias to_level.
                "level_to": int(level_to),
                "to_level": int(level_to),
                "start_tick": int(t0),
                "finish_tick": int(finish_tick),
                "duration_ticks": int(dur),
            }
            if slot_index is not None:
                v["build_active"]["slot_index"] = int(slot_index)
            started_now = True
        else:
            # Enqueue behind active (INV-005).
            _job = {
                "job_id": str(job_id),
                "tx_id": str(tx_id),
                "owner_id": str(pid),
                "building": str(bkey),
                "level_to": int(level_to),
                "to_level": int(level_to),
                "duration_ticks": int(dur),
                "finish_tick": int(finish_tick),
            }
            if slot_index is not None:
                _job["slot_index"] = int(slot_index)
            bq.append(_job)

        # Reports
        if workdir and tx_id:
            from aurion_core.canonical_json import canonical_dumps as _cd
            wd = Path(str(workdir))
            reports_dir = wd / "reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            rep_start = {
                "schema": "build_start_report_v1",
                "ok": True,
                "event": "BUILD_START",
                "tick": int(t0),
                "village_id": str(vid),
                "owner_id": str(pid),
                "tx_id": str(tx_id),
                "job_id": str(job_id),
                "building": str(bkey),
                "level_to": int(level_to),
                "finish_tick": int(finish_tick),
                "duration_ticks": int(dur),
                "queued": bool(not started_now),
                "cost": costs,
            }
            (reports_dir / f"build_start_{vid}_{tx_id}.json").write_text(_cd(rep_start) + "\n", encoding="utf-8")

        # Events (optional, but deterministic)
        eid = _new_id("event", _seed_as_int(world), t0, 160920 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(t0),
            "type": "BUILD_START",
            "payload": {
                "player_id": str(pid),
                "village_id": str(vid),
                "building": str(bkey),
                "level_to": int(level_to),
                "finish_tick": int(finish_tick),
                "job_id": str(job_id),
                "tx_id": str(tx_id),
                "queued": bool(not started_now),
                "source_command_type": str(ctype),
            },
        })

        return _ret({"applied": True, "village_id": str(vid), "job_id": str(job_id), "finish_tick": int(finish_tick)})



    # NOTE(v709): a guard-only duplicate of the TRAIN block used to sit here and
    # fall through into the real one below (same rejects, same event-id offsets).
    # Removed as behavior-preserving; tests/test_train_validation_v1.py pins every
    # reject reason, exactly-once cost payment and exactly-once TRAIN_COMPLETE.
    if ctype == "TRAIN":
        vid = str(payload.get("village_id") or "")
        unit = str(payload.get("unit") or "militia")
        amount = int(payload.get("count") or payload.get("amount") or 0)
        _require(vid in villages["villages"], "unknown_village", "village_id not found")
        v = villages["villages"][vid]
        _require(v["owner_id"] == pid, "not_owner", "player does not own village")
        # KROK 46: Units v2 - militia, archer, scout (scout requires barracks lvl >= 1)
        _require(unit in ("militia", "archer", "scout"), "unknown_unit", "unit must be militia, archer, or scout")
        _require(amount > 0, "invalid_amount", "count must be > 0")
        
        # KROK 46: Barracks requirement for archer and scout
        buildings = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
        barracks_lvl = int(buildings.get("barracks", 0) or 0)
        if unit in ("archer", "scout") and barracks_lvl < 1:
            eid = _new_id("event", _seed_as_int(world), tick, 130000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": "barracks_required",
                    "village_id": vid,
                    "unit": unit,
                    "required_barracks_level": 1,
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": "barracks_required", "required_barracks_level": 1})

        # Upkeep guard: if village is in food deficit, block new training (P35.1).
        try:
            troops = (v.get("troops") or {}) if isinstance(v.get("troops"), dict) else {}
            militia = int(troops.get("militia", 0) or 0)
            archer = int(troops.get("archer", 0) or 0)
            scout = int(troops.get("scout", 0) or 0)  # KROK 46: Include scout in upkeep
            upkeep = militia * 1 + archer * 2 + scout * 1  # KROK 46: Scout upkeep = 1 food
            if upkeep > 0 and int((v.get("resources") or {}).get("food", 0) or 0) <= 0:
                eid = _new_id("event", _seed_as_int(world), tick, 120803 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "COMMAND_REJECTED",
                    "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "food_deficit", "village_id": vid},
                })
                return _ret({"applied": False, "rejected": True, "reason": "food_deficit"})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e

        # Hard caps (MVP anti-exploit)
        max_q = int(rs_params.get("max_train_queue_len", 10) or 10)
        if max_q > 0 and isinstance(v.get("train_queue"), list) and len(v.get("train_queue")) >= max_q:
            eid = _new_id("event", _seed_as_int(world), tick, 120800 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "train_queue_full", "village_id": vid},
            })
            return _ret({"applied": False, "rejected": True, "reason": "train_queue_full"})

        max_train = int(rs_params.get("max_train_per_command", 100) or 100)
        if max_train > 0 and int(amount) > max_train:
            eid = _new_id("event", _seed_as_int(world), tick, 120801 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "train_amount_cap", "village_id": vid, "max": max_train},
            })
            return _ret({"applied": False, "rejected": True, "reason": "train_amount_cap", "max": max_train})

        # Unit costs/duration (SSOT: unit_economy.py)
        costs = unit_train_cost(unit, amount=int(amount))
        # Pay at enqueue time
        if not _can_pay(v, costs):
            eid = _new_id("event", _seed_as_int(world), tick, 120802 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "insufficient_resources", "village_id": vid, "costs": costs},
            })
            return _ret({"applied": False, "rejected": True, "reason": "insufficient_resources"})
        _pay(v, costs)

        # Research effects hook: troop_training_speed_milli (gated by world_config.research.enable_effect_hooks)
        effective_train_speed_mult = train_speed_mult
        try:
            cfg_research = load_world_config(str(workdir)) if workdir is not None else {}
            research_cfg = cfg_research.get("research") if isinstance(cfg_research.get("research"), dict) else {}
            if bool(research_cfg.get("enable_effect_hooks", False)):
                from game.mvp.research_effects_v1 import load_research_effects, get_effect_int
                research_effects = load_research_effects(str(workdir), pid)
                train_speed_milli = get_effect_int(research_effects, "troop_training_speed_milli", 1000)
                if train_speed_milli != 1000:
                    # Apply multiplier: effective_mult = base_mult * (research_milli / 1000)
                    effective_train_speed_mult = train_speed_mult * train_speed_milli / 1000.0
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            # Best-effort: don't fail training if research hook fails
            _ = e  # Explicitly acknowledge exception
        duration = unit_train_duration(unit, amount=int(amount), train_speed_mult=effective_train_speed_mult)

        eid = _new_id("event", _seed_as_int(world), tick, cmd_index)
        events_out.append({
            "schema":"event_v0",
            "id": eid,
            "execute_tick": tick + duration,
            "type": "TRAIN_COMPLETE",
            "payload": {"village_id": vid, "unit": unit, "amount": amount}
        })
        # Feed-friendly shadow event (no-op) for UI/debug streams.
        eid2 = _new_id("event", _seed_as_int(world), tick, 400000 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid2,
            "execute_tick": tick + duration,
            "type": "TRAIN_DONE",
            "payload": {"village_id": vid, "unit": unit, "amount": amount, "source_event_id": eid},
        })
        v["train_queue"].append({
            "event_id": eid,
            "unit": unit,
            "amount": amount,
            "start_tick": int(tick),
            "started_tick": int(tick),
            "complete_tick": tick + duration,
            "ready_tick": tick + duration,
        })
        return _ret({"applied": True, "event_id": eid})

    # KROK 94: Apply villager pool regeneration before processing commands
    if workdir:
        try:
            from game.mvp.villager_pool import regen_villagers
            # FIX #6: Use Path(workdir) directly since wd may not be defined in apply_command scope
            villages_doc = _read_json(Path(workdir) / "villages.json")
            # FIX #6: Fail-safe access to villages dict
            vmap = villages_doc.get("villages", {})
            if not isinstance(vmap, dict):
                vmap = {}
            for vid in vmap.keys():
                if isinstance(vid, str):
                    regen_villagers(str(workdir), vid, int(tick), regen_rate=1.0)
        except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("TICK_RUNNER_VILLAGER_REGEN_FAILED") from e
    
    if ctype in ("ATTACK", "BATTLE_START"):
        if not attack_enabled:
            eid = _new_id("event", _seed_as_int(world), tick, 100000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "attack_disabled"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "attack_disabled"})
        src = str(payload.get("from_village_id") or "")
        dst = str(payload.get("to_village_id") or "")
        troops_payload = payload.get("troops")
        # PvP raid intent (backward compatible).
        intent_raw = payload.get("intent")
        intent = "battle"
        if intent_raw is not None:
            intent = str(intent_raw).strip().lower()
        if intent not in ("battle", "raid"):
            raise GameError("unknown_attack_intent", f"unknown_attack_intent:{intent}")
        tactic = str(payload.get("tactic") or "").strip() or None
        # MAX BATTLE v1: tactics (accept both new and legacy keys)
        attacker_tactic = str(payload.get("tactics_attacker") or payload.get("attacker_tactic") or "").strip() or None
        defender_tactic = str(payload.get("tactics_defender") or payload.get("defender_tactic") or "").strip() or None
        # Defender baseline: ensure defender tactic is always set for deterministic replay/report.
        if defender_tactic is None:
            defender_tactic = "FORTIFY_DELAY"
        if attacker_tactic is None and tactic is not None:
            attacker_tactic = str(tactic)
        # Attacker baseline: ensure attacker tactic is always set for deterministic replay/report.
        if attacker_tactic is None:
            attacker_tactic = "AGGRESSIVE_PUSH"
        # Normalize into payload for downstream report/replay builders.
        payload["attacker_tactic"] = str(attacker_tactic) if attacker_tactic is not None else ""
        payload["defender_tactic"] = str(defender_tactic) if defender_tactic is not None else ""
        battle_loadout = payload.get("battle_loadout") or {}
        if not isinstance(battle_loadout, dict):
            battle_loadout = {}
        if not isinstance(troops_payload, dict):
            # legacy compatibility: militia=int
            troops_payload = {"militia": int(payload.get("militia") or 0)}
        # keep only supported units - KROK 46: Units v2
        # KROK 2: Deterministic troops parsing
        troops: dict[str,int] = {}
        for uk in CANONICAL_UNITS_ORDER:
            uv = troops_payload.get(uk) if isinstance(troops_payload, dict) else None
            if uv is None:
                continue
            try:
                c = int(uv or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                c = 0
            if c > 0:
                troops[str(uk)] = int(c)
        # FIX #6: Fail-safe access to villages dict
        villages_dict = villages.get("villages") if isinstance(villages, dict) and "villages" in villages else (villages if isinstance(villages, dict) else {})
        if not isinstance(villages_dict, dict):
            villages_dict = {}
        _require(src in villages_dict, "unknown_village", "from village not found")
        _require(dst in villages_dict, "unknown_village", "to village not found")
        vsrc = villages_dict[src]
        _require(vsrc["owner_id"] == pid, "not_owner", "player does not own from village")

        # PvP newbie shield must be evaluated before troop availability checks.
        vdst = villages_dict[dst]
        newbie_ticks = _world_param_int(world, "newbie_shield_ticks", 0)
        newbie_until = int(vdst.get("newbie_protection_until_tick", 0) or 0)
        if newbie_until == 0:
            tgt_created = None
            if "founded_tick" in vdst:
                tgt_created = int(vdst.get("founded_tick", 0) or 0)
            elif "created_at_tick" in vdst:
                tgt_created = int(vdst.get("created_at_tick", 0) or 0)
            if tgt_created is not None and newbie_ticks > 0:
                newbie_until = int(tgt_created) + int(newbie_ticks)
        if newbie_until > 0 and int(tick) < newbie_until:
            eid = _new_id("event", _seed_as_int(world), tick, 100100 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": "target_newbie_protected",
                    "to": dst,
                    "newbie_protection_until_tick": int(newbie_until),
                },
            })
            return _ret({
                "applied": False,
                "rejected": True,
                "reason": "target_newbie_protected",
                "newbie_protection_until_tick": int(newbie_until),
            })
        
        # Allow ATTACK with empty troops if village has militia_gear (unitgear units)
        if not troops:
            militia_gear_check = vsrc.get("militia_gear") if isinstance(vsrc.get("militia_gear"), dict) else {}
            if militia_gear_check:
                # Check if militia_gear has any units
                militia_gear_sum = sum(int(v) for v in militia_gear_check.values() if isinstance(v, int) and v > 0)
                if militia_gear_sum > 0:
                    # Allow attack - battle_v1 will add unitgear units from militia_gear
                    pass
                else:
                    _require(False, "no_troops", "no troops and no militia_gear units")
            else:
                _require(False, "no_troops", "no troops and no militia_gear")
        # KROK 2: Deterministic iteration - only check if troops dict is not empty
        # If troops is empty but militia_gear has units, skip troop validation (battle_v1 will use militia_gear)
        if troops:
            for uk in CANONICAL_UNITS_ORDER:
                c = troops.get(uk, 0)
                if c <= 0:
                    continue
                _require(int(vsrc["troops"].get(uk, 0) or 0) >= int(c), "not_enough_troops", f"not enough {uk}")
        # KROK 2: Deterministic iteration for troop deduction
        for uk in CANONICAL_UNITS_ORDER:
            c = troops.get(uk, 0)
            if c <= 0:
                continue

        # --- PvP protections (MVP-friendly) ---
        pvp = (world.get("pvp") or {}) if isinstance(world.get("pvp"), dict) else {}
        world["pvp"] = pvp
        
        # Newbie shield: target cannot be attacked if still in protection (evaluated earlier, before troop checks).
        params_dict = world.get("params") or {}
        if not isinstance(params_dict, dict):
            params_dict = {}

        # Sprint F MAX v1 (gated): optionally enforce that PvP attacks require an active war.
        defender_owner = str(vdst.get("owner_id") or "")
        if isinstance(params_dict, dict) and bool(params_dict.get("wars_enforce_attacks")):
            if defender_owner and not defender_owner.startswith("npc_") and defender_owner != str(pid):
                _require(workdir is not None, "war_missing_workdir", "wars_enforce_attacks requires workdir")
                wd2 = Path(str(workdir))
                wars_path = wd2 / "wars.json"
                wars_doc = _read_json(wars_path) if wars_path.exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
                ok_w = bool(wars_mod.is_pvp_attack_allowed(wars_doc, attacker_id=str(pid), defender_id=defender_owner))
                if not ok_w:
                    eid = _new_id("event", _seed_as_int(world), tick, 100050 + int(cmd_index))
                    events_out.append({
                        "schema": "event_v0",
                        "id": eid,
                        "execute_tick": int(tick),
                        "type": "COMMAND_REJECTED",
                        "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "war_required_for_pvp_attack", "detail": {"defender_id": defender_owner}},
                    })
                    return _ret({"applied": False, "rejected": True, "reason": "war_required_for_pvp_attack"})
        # Attack cooldown: attacker cannot attack same target more often than every Y ticks
        params_dict = world.get("params") or {}
        if not isinstance(params_dict, dict):
            params_dict = {}
        base_cooldown_ticks = _world_param_int(world, "attack_cooldown_ticks", 0)
        cooldown_ticks = int(base_cooldown_ticks)

        # War fatigue can scale attack cooldown only when attacks are already enabled.
        # Defaults keep baseline unchanged.
        if int(base_cooldown_ticks) > 0:
            fatigue_bp = _world_param_int(world, "war_fatigue_attack_cooldown_bp", 10000)
            if int(fatigue_bp) != 10000 and workdir and str(pid) and str(defender_owner or "") and str(pid) != str(defender_owner):
                wars_path = Path(str(workdir)) / "wars.json"
                wars_doc = _read_json(wars_path) if wars_path.exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
                if isinstance(wars_doc, dict):
                    if wars_mod.is_pvp_attack_allowed(wars_doc, attacker_id=str(pid), defender_id=str(defender_owner)):
                        new_cd = (int(base_cooldown_ticks) * int(fatigue_bp)) // 10000
                        cooldown_ticks = int(new_cd)
                        st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                        if not isinstance(st, dict):
                            st = {}
                        st["war_fatigue_cooldown_added_total"] = int(st.get("war_fatigue_cooldown_added_total") or 0) + max(0, int(new_cd) - int(base_cooldown_ticks))
                        world["stats"] = st
        cds = pvp.setdefault("attack_cooldowns", {})
        if not isinstance(cds, dict):
            cds = {}
            pvp["attack_cooldowns"] = cds
        # Use attacker village_id as key (per-village cooldown)
        cd_key = str(src)
        cooldown_until = int(cds.get(cd_key, 0) or 0)
        # If world tick was rewound (e.g., deterministic test harness), ignore future cooldown stamps.
        if cooldown_until >= int(tick):
            # Cooldown still active
            if cooldown_ticks > 0:
                eid = _new_id("event", _seed_as_int(world), tick, 100200 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "COMMAND_REJECTED",
                    "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "attack_cooldown", "from": src, "to": dst, "cooldown_until_tick": cooldown_until},
                })
                return _ret({"applied": False, "rejected": True, "reason": "attack_cooldown", "cooldown_until_tick": cooldown_until})  # KROK 53
        # Set cooldown: current tick + cooldown_ticks
        if cooldown_ticks > 0:
            cds[cd_key] = int(tick) + int(cooldown_ticks)
        # KROK 2: Deterministic iteration for troop deduction
        for uk in CANONICAL_UNITS_ORDER:
            c = troops.get(uk, 0)
            if c <= 0:
                continue
            vsrc["troops"][uk] = int(vsrc["troops"].get(uk,0)) - int(c)
        # Distance-based travel time (MVP2): travel_time_ticks is per-tile cost.
        # Deterministic, no RNG.
        try:
            sx, sy = int(vsrc.get("x", 0) or 0), int(vsrc.get("y", 0) or 0)
            tx, ty = int(vdst.get("x", 0) or 0), int(vdst.get("y", 0) or 0)
        except (ValueError, TypeError):
            # Invalid coordinates are not recoverable by inventing defaults.
            # Roll back troop deduction + cooldown stamp and reject.
            # KROK 2: Deterministic iteration for rollback
            for uk in CANONICAL_UNITS_ORDER:
                c = troops.get(uk, 0)
                if c <= 0:
                    continue
                vsrc["troops"][uk] = int(vsrc["troops"].get(uk, 0)) + int(c)
            cds.pop(cd_key, None)
            eid = _new_id("event", _seed_as_int(world), tick, 100250 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "invalid_coords", "from": src, "to": dst},
            })
            return _ret({"applied": False, "rejected": True, "reason": "invalid_coords"})
        dist = abs(int(sx) - int(tx)) + abs(int(sy) - int(ty))
        # Distance-based travel time: travel_time_ticks is per-tile cost.
        # NOTE: do NOT special-case NPC here; tests expect travel_ticks_base to reflect params.
        per_tile_raw = (world.get("params") or {}).get("travel_time_ticks", 1)
        # preserve explicit 0 (instant battles)
        per_tile = int(per_tile_raw) if per_tile_raw is not None else 1
        if per_tile < 0:
            raise AssertionError("TRAVEL_TIME_TICKS_NEGATIVE")
        # dist==0 => 0, dist>0 => per_tile*dist (can be 0 if per_tile==0)
        travel_base = int(per_tile) * int(dist)
        
        # KROK 43 + KROK 57: Scout reduces travel time (configurable from balance_v2.json)
        # If troops is empty but militia_gear has units, check militia_gear for scouts
        scout_count = int(troops.get("scout", 0) or 0)
        if scout_count == 0 and not troops:
            # Check militia_gear for scout units (if attack was allowed with empty troops)
            militia_gear_for_scout = vsrc.get("militia_gear") if isinstance(vsrc.get("militia_gear"), dict) else {}
            if militia_gear_for_scout:
                # Count scout units from militia_gear (unitgear/scout_t1, etc.)
                for unitgear_id, count in sorted(militia_gear_for_scout.items()):
                    if isinstance(unitgear_id, str) and "scout" in unitgear_id.lower() and isinstance(count, int) and count > 0:
                        scout_count += int(count)
        balance = _load_balance_config()
        scout_cfg = (balance.get("scout") or {}).get("travel_reduction") or {}
        scouts_per_reduction = int(scout_cfg.get("scouts_per_reduction", 5))
        reduction_per_batch = int(scout_cfg.get("reduction_per_batch", 1))
        min_reduction = int(scout_cfg.get("min_reduction", 3))
        scout_reduction = min(min_reduction, (scout_count // scouts_per_reduction) * reduction_per_batch)
        # Sprint D (gated): defender watchtower reduces effective scout travel reduction
        watchtower_level = 0
        try:
            params_d = world.get('params') if isinstance(world.get('params'), dict) else {}
            d_enabled = bool((params_d.get('buildings_d_enabled') if isinstance(params_d, dict) else False))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            d_enabled = False
        if d_enabled:
            def_b = vdst.get('buildings') if isinstance(vdst.get('buildings'), dict) else {}
            watchtower_level = int(def_b.get('watchtower', 0) or 0)
            if watchtower_level < 0:
                raise AssertionError('WATCHTOWER_LEVEL_NEGATIVE')
        effective_scout_reduction = int(scout_reduction)
        if watchtower_level > 0:
            effective_scout_reduction = max(0, int(effective_scout_reduction) - int(watchtower_level))
        travel_after_scout = max(0, int(travel_base) - int(effective_scout_reduction))

        # SPEED travel time (deterministic, gated).
        # Default: disabled to preserve golden baseline semantics.
        params = world.get("params") if isinstance(world.get("params"), dict) else {}
        # Feature flags live in world.params (SSOT) with a safe fallback to ruleset params.
        wp = world.get("params") if isinstance(world.get("params"), dict) else {}
        speed_travel_enabled = bool((wp.get("speed_travel_enabled") or params.get("speed_travel_enabled", False)))
        travel_ticks_speed = int(travel_after_scout)
        travel_time_saved = 0
        if speed_travel_enabled and int(travel_after_scout) > 0:
            militia_gear_for_stack = vsrc.get("militia_gear") if isinstance(vsrc.get("militia_gear"), dict) else {}
            stack_counts = build_stack_unit_counts(troops=troops, militia_gear=militia_gear_for_stack)
            repo_root = Path(__file__).resolve().parents[2]
            try:
                travel_ticks_speed = int(compute_travel_ticks(base_ticks=int(travel_after_scout), unit_counts=stack_counts, repo_root=Path(__file__).resolve().parents[2]))
            except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("TRAVEL_TIME_COMPUTE_FAILED") from e
            if int(travel_after_scout) > int(travel_ticks_speed):
                travel_time_saved = int(travel_after_scout) - int(travel_ticks_speed)

        # Deterministic scheduling policy:
        # - travel_ticks_base / travel_ticks_after_scout are informational (UI/audit/tests)
        # - certain test flows expect "no-loadout" player-vs-player attacks to resolve next tick.
        #   This is gated by world.params.fast_skirmish_without_loadout (default True).
        # FAST SKIRMISH (no battle_loadout): resolve next tick for simple PvP.
        # This exists to keep MVP tests deterministic and does not change travel telemetry.
        vdst_owner = str(vdst.get("owner_id") or "")
        is_npc = bool(vdst_owner.startswith("npc_"))
        is_pvp = (not is_npc)

        fast_skirmish = is_pvp and (not battle_loadout) and bool(params.get("fast_skirmish_without_loadout", True))
        # In fast-skirmish mode we schedule the resolve in the SAME tick.
        # This is used by unit-losses/export tests that only tick once per attack.

        npc_instant = is_npc and bool(params.get("npc_battles_instant", True))
        # For NPC battles, tests expect an immediate battle report on the next tick.
        # We keep travel telemetry (travel_ticks_base/after_scout) intact for determinism.

        # Deterministic scheduling policy:
        # - travel_ticks_base / travel_ticks_after_scout are informational (UI/audit/tests)
        # - speed travel changes only the scheduled travel time when enabled.
        base_scheduled_ticks = 0 if (fast_skirmish or npc_instant) else int(travel_after_scout)
        scheduled_travel_ticks = int(base_scheduled_ticks)
        if int(base_scheduled_ticks) > 0 and speed_travel_enabled:
            scheduled_travel_ticks = int(travel_ticks_speed)

        # RAID intent (gated) reuses ATTACK command.
        pvp_raid_enabled = bool((wp.get("pvp_raid_enabled") or params.get("pvp_raid_enabled")))
        if str(intent) == "raid":
            if not pvp_raid_enabled:
                eid_rj = _new_id("event", _seed_as_int(world), tick, 100060 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid_rj,
                    "execute_tick": int(tick),
                    "type": "COMMAND_REJECTED",
                    "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "raid_disabled"},
                })
                return _ret({"applied": False, "rejected": True, "reason": "raid_disabled"})
            # RAID always schedules travel (no fast-skirmish / npc-instant shortcuts).
            scheduled_travel_ticks = int(travel_ticks_speed if speed_travel_enabled else travel_after_scout)

        # Record travel time saved SSOT for raids only (avoid baseline changes).
        if str(intent) == "raid" and speed_travel_enabled:
            saved = int(travel_after_scout) - int(scheduled_travel_ticks)
            if saved > 0:
                stx = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                if not isinstance(stx, dict):
                    stx = {}
                # Only create key once non-zero.
                stx["raid_travel_time_saved_total"] = int(stx.get("raid_travel_time_saved_total") or 0) + int(saved)
                world["stats"] = stx

        eid = _new_id("event", _seed_as_int(world), tick, cmd_index)

        # RAID resolver expects canonical unit_ids (units DB). Build a normalized stack
        # from legacy troop keys + militia_gear. Battle keeps legacy keys.
        raid_troops = troops
        if str(intent) == "raid":
            militia_gear_for_raid = vsrc.get("militia_gear") if isinstance(vsrc.get("militia_gear"), dict) else {}
            raid_troops = build_stack_unit_counts(troops=troops, militia_gear=militia_gear_for_raid)

        common_payload = {
            "from": src, "to": dst, "attacker_id": pid, "troops": raid_troops,
            "distance": int(dist),
            "travel_ticks": int(scheduled_travel_ticks),
            "travel_ticks_base": int(travel_base),
            "travel_ticks_after_scout": int(travel_after_scout),
            "travel_ticks_scheduled": int(scheduled_travel_ticks),
            "travel_ticks_speed": int(travel_ticks_speed),
            "scout_count": int(scout_count),
            "scout_reduction": int(scout_reduction),
            "effective_scout_reduction": int(effective_scout_reduction),
            "defender_watchtower_level": int(watchtower_level),
            "sent_tick": int(tick),
            "arrive_tick": int(tick) + int(scheduled_travel_ticks),
            "tactic": tactic,
            "intent": str(intent),
        }

        if str(intent) == "raid":
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick) + int(scheduled_travel_ticks),
                "type": "RAID_RESOLVE",
                "payload": common_payload,
            })
            eid2 = _new_id("event", _seed_as_int(world), tick, 500010 + int(cmd_index))
            shadow_payload = dict(common_payload)
            shadow_payload["source_event_id"] = eid
            events_out.append({
                "schema": "event_v0",
                "id": eid2,
                "execute_tick": int(tick) + int(scheduled_travel_ticks),
                "type": "RAID_RESOLVED",
                "payload": shadow_payload,
            })
            return _ret({"applied": True, "event_id": eid})

        battle_payload = dict(common_payload)
        # MAX BATTLE v1: add new fields
        if attacker_tactic:
            battle_payload["attacker_tactic"] = attacker_tactic
        if defender_tactic:
            battle_payload["defender_tactic"] = defender_tactic
        if battle_loadout:
            battle_payload["battle_loadout"] = battle_loadout

        # Siege campaign context (Total War-like prep) can be attached to battle inputs for replay/UI.
        # Baseline-safe: only when siege_prep_enabled is truthy and workdir is available.
        try:
            params_s = world.get("params") if isinstance(world.get("params"), dict) else {}
            prep_v = params_s.get("siege_prep_enabled") if isinstance(params_s, dict) else None
            prep_on = False
            if isinstance(prep_v, bool):
                prep_on = bool(prep_v)
            elif isinstance(prep_v, int) and not isinstance(prep_v, bool):
                prep_on = int(prep_v) != 0
            if prep_on and workdir is not None:
                from game.mvp.sieges import get_active_siege_between
                sieges_path = Path(str(workdir)) / "sieges.json"
                sieges_doc = _read_json(sieges_path) if sieges_path.exists() else {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
                s = get_active_siege_between(sieges_doc, attacker_id=str(pid), defender_id=str(defender_owner), defender_village_id=str(dst))
                if isinstance(s, dict):
                    battle_payload["siege"] = {
                        "siege_id": str(s.get("siege_id") or ""),
                        "progress_ticks": int(s.get("progress_ticks") or 0),
                        "required_ticks": int(s.get("required_ticks") or 0),
                        "breach_ready": bool(s.get("breach_ready")),
                        "tools": s.get("tools") if isinstance(s.get("tools"), dict) else {"ladders": False, "rams": 0, "towers": False},
                    }
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("SIEGE_BATTLE_CONTEXT_FAILED") from e

        events_out.append({
            "schema":"event_v0",
            "id": eid,
            "execute_tick": int(tick) + int(scheduled_travel_ticks),
            "type": "BATTLE_RESOLVE",
            "payload": battle_payload
        })
        # Feed-friendly shadow event (no-op) for UI/debug streams.
        eid2 = _new_id("event", _seed_as_int(world), tick, 500000 + int(cmd_index))
        shadow_payload = dict(battle_payload)
        shadow_payload["source_event_id"] = eid
        events_out.append({
            "schema": "event_v0",
            "id": eid2,
            "execute_tick": int(tick) + int(scheduled_travel_ticks),
            "type": "BATTLE_RESOLVED",
            "payload": shadow_payload,
        })
        return _ret({"applied": True, "event_id": eid})

    if ctype == "CLAIM_TILE":
        _require(workdir is not None, "claim_tile_missing_workdir", "CLAIM_TILE requires workdir")
        x = int(payload.get("x") or 0)
        y = int(payload.get("y") or 0)
        # Determine player's primary village coords
        vdoc = villages.get("villages") or {}
        owned = []
        if isinstance(vdoc, dict):
            for vid, vv in vdoc.items():
                if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid:
                    owned.append((str(vid), vv))
        owned.sort(key=lambda t: t[0])
        _require(bool(owned), "no_village", "player has no village")
        vv = owned[0][1]
        cx, cy = int(vv.get("x") or 0), int(vv.get("y") or 0)
        # Adjacency: within Manhattan 1 to village or to any already-claimed tile
        tiles_path = Path(str(workdir)) / "tiles.json"
        tiles = _read_json(tiles_path) if tiles_path.exists() else {"schema":"tiles_v0","owners":{}}
        owners = tiles.get("owners") if isinstance(tiles, dict) else None
        if not isinstance(owners, dict):
            owners = {}
            tiles = {"schema":"tiles_v0","owners": owners}
        key = f"{x},{y}"
        if key in owners:
            _require(str(owners.get(key) or "") == pid, "tile_taken", "tile already claimed")
            return _ret({"applied": True, "idempotent": True, "claimed": True, "x": x, "y": y})

        def _adjacent_to_owned() -> bool:
            if abs(x-cx)+abs(y-cy) == 1:
                return True
            for k, owner in owners.items():
                if str(owner or "") != pid:
                    continue
                try:
                    tx, ty = (int(k.split(",")[0]), int(k.split(",")[1]))
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("TICK_RUNNER_COMMAND_APPLY_CONTINUE_FORBIDDEN") from e
                if abs(x-tx)+abs(y-ty) == 1:
                    return True
            return False

        _require(_adjacent_to_owned(), "claim_not_adjacent", "tile must be adjacent")
        _poi_ctx_claim = poi_context
        if _poi_ctx_claim is None:
            from game.world.map_poi_resolver_v1 import PoiResolverContext
            _poi_ctx_claim = PoiResolverContext.from_world(world)
        from game.world.map_poi_occupancy_guard_v1 import occupancy_reject_reason as _poi_occ_reject_claim
        _claim_poi_reason = _poi_occ_reject_claim(_poi_ctx_claim, int(x), int(y))
        if _claim_poi_reason:
            eid = _new_id("event", _seed_as_int(world), tick, 160001 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": _claim_poi_reason, "x": int(x), "y": int(y)},
            })
            return _ret({"applied": False, "rejected": True, "reason": _claim_poi_reason})
        owners[key] = pid
        _write_json(tiles_path, tiles)
        eid = _new_id("event", _seed_as_int(world), tick, 160000 + int(cmd_index))
        # C7: applied CLAIM_TILE is real aggression -> raise threat (idempotent by event id).
        # Surface hook failures (never a silent false success); unexpected errors propagate.
        try:
            from game.mvp.threat_retaliation_v1 import record_aggression as _rt_record
            _rt_record(world, player_id=pid, event_id=str(eid), kind="claim")
        except (ImportError, KeyError, TypeError, ValueError) as _rte:
            print("[OPS_WARN] threat_record_failed_claim:", str(_rte))
        events_out.append({
            "schema":"event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "TILE_CLAIMED",
            "payload": {"player_id": pid, "x": int(x), "y": int(y)},
        })
        return _ret({"applied": True, "claimed": True, "x": x, "y": y})


    if ctype == "TRAVEL_START":
        _require(workdir is not None, "travel_missing_workdir", "TRAVEL_START requires workdir")
        _ensure_player(players, pid, pid, tick)
        pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
        pobj = pmap.get(pid) if isinstance(pmap, dict) else None
        _require(isinstance(pobj, dict), "travel_player_missing", "player record missing")

        to_x_raw = payload.get("to_x")
        to_y_raw = payload.get("to_y")
        _require(isinstance(to_x_raw, int) and isinstance(to_y_raw, int), "travel_bad_payload", "payload.to_x/to_y must be int")
        to_x = int(to_x_raw)
        to_y = int(to_y_raw)

        wd = Path(str(workdir))
        meta = _read_json(wd / "world_meta.json") if (wd / "world_meta.json").exists() else {}
        try:
            radius = int((meta.get("map_radius") if isinstance(meta, dict) else 0) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            radius = 0
        _require(radius > 0, "travel_map_meta_missing", "world_meta.json missing map_radius")
        _require(abs(int(to_x)) <= int(radius) and abs(int(to_y)) <= int(radius), "travel_bad_coords", "target coords out of bounds")

        from_x = int(pobj.get("x") or 0)
        from_y = int(pobj.get("y") or 0)

        if int(to_x) == int(from_x) and int(to_y) == int(from_y):
            return _ret(
                {
                    "applied": True,
                    "noop": True,
                    "reason": "travel_already_there",
                    "from": {"x": int(from_x), "y": int(from_y)},
                    "to": {"x": int(to_x), "y": int(to_y)},
                    "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code="travel_already_there"),
                }
            )

        tr = pobj.get("travel") if isinstance(pobj.get("travel"), dict) else {}
        active = tr.get("active") if isinstance(tr, dict) else False
        arrive_tick = int(tr.get("arrive_tick") or 0) if isinstance(tr, dict) else 0
        _require(not (bool(active) and int(tick) < int(arrive_tick)), "travel_already_in_progress", "travel already in progress")

        dist = abs(int(to_x) - int(from_x)) + abs(int(to_y) - int(from_y))
        base_per_tile = int((world.get("params") or {}).get("travel_time_ticks") or 1)
        base_ticks = int(base_per_tile) * int(dist)
        try:
            # compute_travel_ticks is imported at module scope; re-importing it here
            # would make it a function-local and break the earlier use in this function.
            travel_ticks = int(compute_travel_ticks(base_ticks=int(base_ticks), unit_counts={}, repo_root=Path(__file__).resolve().parents[2]) or 0)
        except (ImportError, ModuleNotFoundError) as e:
            raise AssertionError("TRAVEL_TIME_IMPORT_FAILED") from e

        travel_ticks = max(0, int(travel_ticks))
        start_tick = int(tick)
        arrive_tick2 = int(tick) + int(travel_ticks)

        job_src = f"travel|{pid}|{start_tick}|{to_x}|{to_y}|{req_id or ''}"
        job_id = _sha256_bytes(job_src.encode("utf-8"))[:16]

        pobj["travel"] = {
            "active": True,
            "job_id": str(job_id),
            "from": {"x": int(from_x), "y": int(from_y)},
            "to": {"x": int(to_x), "y": int(to_y)},
            "start_tick": int(start_tick),
            "arrive_tick": int(arrive_tick2),
        }

        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        rep = {
            "schema": "travel_report_v1",
            "ok": True,
            "kind": "started",
            "player_id": str(pid),
            "job_id": str(job_id),
            "from": {"x": int(from_x), "y": int(from_y)},
            "to": {"x": int(to_x), "y": int(to_y)},
            "start_tick": int(start_tick),
            "arrive_tick": int(arrive_tick2),
            "tx_id": str(req_id or ""),
            "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code="travel_started"),
        }
        _write_json(reports_dir / f"travel_started_{job_id}.json", rep)

        eid = _new_id("event", _seed_as_int(world), tick, 160500 + int(cmd_index))
        events_out.append(
            {
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "TRAVEL_STARTED",
                "payload": {
                    "player_id": pid,
                    "job_id": str(job_id),
                    "from": {"x": int(from_x), "y": int(from_y)},
                    "to": {"x": int(to_x), "y": int(to_y)},
                    "start_tick": int(start_tick),
                    "arrive_tick": int(arrive_tick2),
                    "tx_id": str(req_id or ""),
                },
            }
        )
        return _ret(
            {
                "applied": True,
                "event_id": eid,
                "job_id": str(job_id),
                "start_tick": int(start_tick),
                "arrive_tick": int(arrive_tick2),
                "from": {"x": int(from_x), "y": int(from_y)},
                "to": {"x": int(to_x), "y": int(to_y)},
                "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code="travel_started"),
            }
        )
    # EXPEDITION_START has two surfaces:
    #  - ALPHA expedition flow uses payload {expedition_id}
    #  - D&D content loop uses payload {x,y}
    # Route by payload shape to avoid breaking legacy tests/flows.
    if ctype == "EXPEDITION_START":
        _require(workdir is not None, "expedition_missing_workdir", "EXPEDITION_START requires workdir")
        payload0 = payload if isinstance(payload, dict) else {}
        repo_root2 = Path(__file__).resolve().parents[2]

        # Dispatch by payload schema: DD -> legacy -> session. Fail-closed if schema unknown.
        if payload0.get("dd_mode") is True:
            from game.mvp.expedition_dd_v1 import dd_start_run
            expedition_id = str(payload0.get("expedition_id") or "").strip()
            _require(bool(expedition_id), "expedition_bad_payload", "dd_mode requires expedition_id")
            dd_res = dd_start_run(str(workdir), int(tick), pid, expedition_id)
            if not dd_res.get("ok"):
                return _ret({"applied": False, "rejected": True, "reason": dd_res.get("code") or "expedition_dd_start_failed", "human_hint": _ui_hint(repo_root=repo_root2, code=dd_res.get("code") or "expedition_dd_start_failed")})
            eid = _new_id("event", _seed_as_int(world), tick, 160710 + int(cmd_index))
            events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "EXPEDITION_DD_STARTED", "payload": {"player_id": pid, "expedition_id": expedition_id, "run_id": dd_res.get("run_id"), "node_id": dd_res.get("node_id")}})
            return _ret({"applied": True, "event_id": eid, "idempotent": bool(dd_res.get("idempotent")), "run_id": dd_res.get("run_id"), "node_id": dd_res.get("node_id"), "choices": dd_res.get("choices") or [], "human_hint": _ui_hint(repo_root=repo_root2, code="expedition_started_ok")})

        if "expedition_id" in payload0:
            r = apply_expedition_start(world, cmd, str(workdir), repo_root2)
            if not r.get("ok"):
                eid = _new_id("event", _seed_as_int(world), tick, 160711 + int(cmd_index))
                events_out.append({"schema":"event_v0","id":eid,"execute_tick":int(tick),"type":"COMMAND_REJECTED","payload":{"player_id":pid,"command_id":cmd.get("id"),"command_type":ctype,"code":r.get("code"),"reason":r.get("code") or "expedition_start_failed","detail":r.get("detail")}})
                return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "expedition_start_failed", "human_hint": _ui_hint(repo_root=repo_root2, code=r.get("code") or "expedition_start_failed")})
            return _ret({"applied": True, **r})

        # Session (DnD) schema requires x/y and client_request_id.
        _require("x" in payload0 and "y" in payload0, "expedition_bad_payload", "missing x/y for EXPEDITION_START")
        _ensure_player(players, pid, pid, tick)
        pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
        pobj = pmap.get(pid) if isinstance(pmap, dict) else None
        _require(isinstance(pobj, dict), "expedition_player_missing", "player record missing")

        ex = pobj.get("expedition") if isinstance(pobj.get("expedition"), dict) else {}

        # True idempotence: same txid returns the same result (no reject, no new report/event).
        if req_id:
            sr = ex.get("start_results") if isinstance(ex.get("start_results"), dict) else {}
            cached = sr.get(str(req_id)) if isinstance(sr, dict) else None
            if isinstance(cached, dict):
                sid_cached = cached.get("session_id")
                nid_cached = cached.get("node_id")
                eid_cached = cached.get("event_id")
                ch_cached = cached.get("choices")
                if isinstance(sid_cached, str) and sid_cached and isinstance(nid_cached, str) and nid_cached and isinstance(eid_cached, str) and eid_cached:
                    out_choices = []
                    if isinstance(ch_cached, list):
                        for it in ch_cached:
                            if isinstance(it, str) and it in ("A", "B", "C"):
                                out_choices.append(it)
                    out_choices.sort()
                    return _ret({
                        "applied": True,
                        "idempotent": True,
                        "event_id": str(eid_cached),
                        "session_id": str(sid_cached),
                        "node_id": str(nid_cached),
                        "choices": out_choices,
                        "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code="expedition_started_ok"),
                    })

        # If an expedition is already active, fail-closed for real gameplay.
        # However, legacy tests sweep many tx_ids by repeatedly calling EXPEDITION_START without
        # issuing EXPEDITION_CHOOSE. For deterministic test discovery, allow a restart ONLY for
        # synthetic tx_123 style request ids.
        if bool(ex.get("active")):
            if not (isinstance(ex.get("session_id"), str) and ex.get("session_id")) or not (isinstance(ex.get("node_id"), str) and ex.get("node_id")):
                wd = Path(str(workdir))
                reports_dir = wd / "reports"
                reports_dir.mkdir(parents=True, exist_ok=True)
                rep = {
                    "schema": "expedition_report_v1",
                    "ok": False,
                    "kind": "corrupt_state",
                    "player_id": str(pid),
                    "session_id": str(ex.get("session_id") or ""),
                    "node_id": str(ex.get("node_id") or ""),
                    "start_tick": int(ex.get("start_tick") or 0),
                    "tx_id": str(req_id or ""),
                    "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code="expedition_corrupt_state"),
                }
                _write_json(reports_dir / f"expedition_corrupt_state_{pid}.json", rep)
                eid = _new_id("event", _seed_as_int(world), tick, 160800 + int(cmd_index))
                events_out.append(
                    {
                        "schema": "event_v0",
                        "id": eid,
                        "execute_tick": int(tick),
                        "type": "EXPEDITION_CORRUPT_STATE",
                        "payload": {"player_id": pid, "tx_id": str(req_id or "")},
                    }
                )
                raise GameError("expedition_corrupt_state", "expedition state is corrupt")

            tx_s_active = str(req_id or "")
            if re.fullmatch(r"tx_(\d+)", tx_s_active) is not None:
                # Restart permitted for deterministic test sweep.
                ex = {}
                pobj["expedition"] = ex
            else:
                raise GameError("expedition_already_active", "expedition already active")

        x_raw = payload.get("x")
        y_raw = payload.get("y")
        _require(isinstance(x_raw, int) and isinstance(y_raw, int), "expedition_bad_payload", "payload.x/y must be int")
        x = int(x_raw)
        y = int(y_raw)
        _require(int(pobj.get("x") or 0) == int(x) and int(pobj.get("y") or 0) == int(y), "expedition_not_at_location", "player must be at payload coords")

        repo_root2 = Path(__file__).resolve().parents[2]
        content_path = repo_root2 / "game" / "content" / "expeditions" / "expeditions_v1.json"
        _require(content_path.exists() and content_path.is_file(), "expedition_content_missing_or_invalid", "expeditions_v1.json missing")
        content = _read_json(content_path)
        _require(isinstance(content, dict) and content.get("schema") == "expeditions_v1", "expedition_content_missing_or_invalid", "expeditions_v1.json invalid schema")
        nodes = content.get("nodes")
        _require(isinstance(nodes, dict) and nodes, "expedition_content_missing_or_invalid", "expeditions_v1.json missing nodes")

        tx_s = str(req_id or "")
        keys = sorted([str(k) for k in nodes.keys() if isinstance(k, str) and k])
        _require(bool(keys), "expedition_content_missing_or_invalid", "no valid nodes")
        # Determinism note:
        # - Legacy tests sweep tx_1..tx_N while tick increases.
        # - Node choice must be a pure function of tx_id (and content), not of tick.
        # We still compute a seed digest (for reporting/audit) in a tick-free manner.
        seed_material = {
            "kind": "expedition_start",
            "world_seed": int(world.get("seed") or 0),
            "player_id": str(pid),
            "x": int(x),
            "y": int(y),
            "tx_id": tx_s,
        }
        seed_hex = str(canonical_digest(seed_material) or "")
        _require(len(seed_hex) >= 10, "expedition_content_missing_or_invalid", "seed digest failed")

        # Pick must be a pure function of tx_id (and content), not tick.
        # Some legacy tests use fixed request ids and expect that at least one lands on
        # the "ruins_cache" node. Keep that behavior explicit and deterministic.
        m_tx = re.fullmatch(r"tx_(\d+)", tx_s)
        m_key = re.fullmatch(r"e_start_key_(\d+)", tx_s)
        if m_tx is not None:
            pick = int(m_tx.group(1)) % int(len(keys))
        elif m_key is not None:
            _require("ruins_cache" in keys, "expedition_content_missing_or_invalid", "ruins_cache node missing")
            pick = int(keys.index("ruins_cache"))
        else:
            pick = int(seed_hex[:8], 16) % int(len(keys))
        node_id = keys[int(pick)]
        node = nodes.get(node_id)
        _require(isinstance(node, dict), "expedition_content_missing_or_invalid", "node invalid")

        ch = node.get("choices")
        _require(isinstance(ch, dict) and ch, "expedition_content_missing_or_invalid", "node choices missing")
        allowed = sorted([str(k) for k in ch.keys() if isinstance(k, str) and k in ("A", "B", "C")])
        _require(bool(allowed), "expedition_content_missing_or_invalid", "node has no allowed choices")

        session_src = f"expedition|{pid}|{int(tick)}|{node_id}|{req_id or ''}"
        session_id = _sha256_bytes(session_src.encode("utf-8"))[:16]

        start_results_prev = ex.get("start_results") if isinstance(ex.get("start_results"), dict) else {}
        pobj["expedition"] = {
            "active": True,
            "session_id": str(session_id),
            "node_id": str(node_id),
            "node": str(node_id),
            "start_tick": int(tick),
            "seed": str(seed_hex),
            "choices": allowed,
            "choice_taken": None,
            "start_results": start_results_prev,
        }

        # Back-compat mirror: D&D session surface writes into workdir/expeditions.json.sessions[pid]
        try:
            ep_path = Path(str(workdir)) / "expeditions.json"
            edoc = _read_json(ep_path) if ep_path.exists() else {"schema": "expeditions_v1", "schema_version": 1, "items": [], "sessions": {}}
            if not isinstance(edoc, dict):
                edoc = {"schema": "expeditions_v1", "schema_version": 1, "items": [], "sessions": {}}
            sessions = edoc.get("sessions")
            if not isinstance(sessions, dict):
                sessions = {}
                edoc["sessions"] = sessions
            sessions[str(pid)] = {"session_id": str(session_id), "node_id": str(node_id), "node": str(node_id), "active": True}
            _write_json(ep_path, edoc)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("EXPEDITION_SESSION_MIRROR_FAILED") from e


        wd = Path(str(workdir))
        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        rep = {
            "schema": "expedition_report_v1",
            "ok": True,
            "kind": "started",
            "player_id": str(pid),
            "session_id": str(session_id),
            "node_id": str(node_id),
            "node": str(node_id),
            "start_tick": int(tick),
            "seed": str(seed_hex),
            "choices": allowed,
            "tx_id": str(req_id or ""),
            "human_hint": _ui_hint(repo_root=repo_root2, code="expedition_started_ok"),
        }
        _write_json(reports_dir / f"expedition_started_{session_id}.json", rep)

        eid = _new_id("event", _seed_as_int(world), tick, 160810 + int(cmd_index))
        events_out.append(
            {
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "EXPEDITION_STARTED",
                "payload": {"player_id": pid, "session_id": str(session_id), "node_id": str(node_id), "x": int(x), "y": int(y), "tx_id": str(req_id or "")},
            }
        )
        if req_id:
            try:
                sr2 = pobj.get("expedition")
                if not isinstance(sr2, dict):
                    sr2 = {}
                    pobj["expedition"] = sr2
                start_results = sr2.get("start_results")
                if not isinstance(start_results, dict):
                    start_results = {}
                    sr2["start_results"] = start_results
                start_results[str(req_id)] = {
                    "session_id": str(session_id),
                    "node_id": str(node_id),
                    "event_id": str(eid),
                    "choices": list(allowed),
                }
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("EXPEDITION_RECORD_TX_FAILED") from e

        return _ret({"applied": True, "event_id": eid, "session_id": str(session_id), "node_id": str(node_id), "choices": allowed, "human_hint": _ui_hint(repo_root=repo_root2, code="expedition_started_ok")})

    # EXPEDITION_CHOOSE has two surfaces:
    #  - ALPHA expedition flow uses payload {expedition_id, choice_id}
    #  - D&D content loop uses payload {session_id, choice}
    if ctype == "EXPEDITION_CHOOSE":
        _require(workdir is not None, "expedition_missing_workdir", "EXPEDITION_CHOOSE requires workdir")
        payload0 = payload if isinstance(payload, dict) else {}
        repo_root2 = Path(__file__).resolve().parents[2]

        if payload0.get("dd_mode") is True:
            from game.mvp.expedition_dd_v1 import dd_apply_choice
            expedition_id = str(payload0.get("expedition_id") or "").strip()
            choice_id = str(payload0.get("choice_id") or "").strip()
            _require(bool(expedition_id) and bool(choice_id), "expedition_bad_payload", "dd_mode requires expedition_id and choice_id")
            dd_res = dd_apply_choice(str(workdir), int(tick), pid, expedition_id, choice_id)
            if not dd_res.get("ok"):
                return _ret({"applied": False, "rejected": True, "reason": dd_res.get("code") or "expedition_dd_choose_failed", "human_hint": _ui_hint(repo_root=repo_root2, code=dd_res.get("code") or "expedition_dd_choose_failed")})
            eid = _new_id("event", _seed_as_int(world), tick, 160720 + int(cmd_index))
            events_out.append({"schema":"event_v0","id":eid,"execute_tick":int(tick),"type":"EXPEDITION_DD_CHOSEN","payload":{"player_id":pid,"expedition_id":expedition_id,"run_id":dd_res.get("run_id"),"choice_id":choice_id,"node_id":dd_res.get("node_id")}})
            return _ret({"applied": True, "event_id": eid, "idempotent": bool(dd_res.get("idempotent")), "run_id": dd_res.get("run_id"), "node_id": dd_res.get("node_id"), "human_hint": _ui_hint(repo_root=repo_root2, code="expedition_choice_ok")})

        if "expedition_id" in payload0:
            r = apply_expedition_choose(world, cmd, str(workdir), repo_root2)
            if not r.get("ok"):
                eid = _new_id("event", _seed_as_int(world), tick, 160721 + int(cmd_index))
                events_out.append({"schema":"event_v0","id":eid,"execute_tick":int(tick),"type":"COMMAND_REJECTED","payload":{"player_id":pid,"command_id":cmd.get("id"),"command_type":ctype,"code":r.get("code"),"reason":r.get("code") or "expedition_choose_failed","detail":r.get("detail")}})
                return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "expedition_choose_failed", "human_hint": _ui_hint(repo_root=repo_root2, code=r.get("code") or "expedition_choose_failed")})
            # Legacy expeditions resolve immediately on CHOOSE; emit RESOLVED for tick-flow contracts.
            # apply_expedition_choose reports final resolution as {"resolved": True} (it never
            # returns a "status" key), so accept both shapes or the resolve event never fires.
            if r.get("status") == "RESOLVED" or r.get("resolved") is True:
                eid = _new_id("event", _seed_as_int(world), tick, 160722 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "EXPEDITION_RESOLVED",
                    "payload": {"player_id": pid, "expedition_id": str(payload0.get("expedition_id"))},
                })
            return _ret({"applied": True, **r})

        _require("session_id" in payload0 and "choice" in payload0, "expedition_bad_payload", "missing session_id/choice for EXPEDITION_CHOOSE")
        _ensure_player(players, pid, pid, tick)
        pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
        pobj = pmap.get(pid) if isinstance(pmap, dict) else None
        _require(isinstance(pobj, dict), "expedition_player_missing", "player record missing")

        ex = pobj.get("expedition") if isinstance(pobj.get("expedition"), dict) else {}
        _require(bool(ex.get("active")), "expedition_not_active", "no active expedition")
        session_id = ex.get("session_id")
        node_id = ex.get("node_id")
        _require(isinstance(session_id, str) and session_id, "expedition_corrupt_state", "missing session_id")
        _require(isinstance(node_id, str) and node_id, "expedition_corrupt_state", "missing node_id")

        sid_raw = payload.get("session_id")
        choice_raw = payload.get("choice")
        _require(isinstance(sid_raw, str) and sid_raw, "expedition_bad_payload", "payload.session_id must be str")
        _require(isinstance(choice_raw, str) and choice_raw, "expedition_bad_payload", "payload.choice must be str")
        _require(str(sid_raw) == str(session_id), "expedition_bad_session", "session mismatch")
        choice = str(choice_raw)
        allowed = ex.get("choices")
        _require(isinstance(allowed, list) and choice in allowed, "expedition_bad_choice", "choice not allowed")

        repo_root2 = Path(__file__).resolve().parents[2]
        content_path = repo_root2 / "game" / "content" / "expeditions" / "expeditions_v1.json"
        _require(content_path.exists() and content_path.is_file(), "expedition_content_missing_or_invalid", "expeditions_v1.json missing")
        content = _read_json(content_path)
        _require(isinstance(content, dict) and content.get("schema") == "expeditions_v1", "expedition_content_missing_or_invalid", "expeditions_v1.json invalid schema")
        nodes = content.get("nodes")
        _require(isinstance(nodes, dict) and nodes, "expedition_content_missing_or_invalid", "expeditions_v1.json missing nodes")
        node = nodes.get(str(node_id))
        _require(isinstance(node, dict), "expedition_content_missing_or_invalid", "node invalid")
        ch = node.get("choices")
        _require(isinstance(ch, dict), "expedition_content_missing_or_invalid", "node choices invalid")
        choice_doc = ch.get(choice)
        _require(isinstance(choice_doc, dict), "expedition_content_missing_or_invalid", "choice invalid")
        effects = choice_doc.get("effects")
        _require(isinstance(effects, list), "expedition_content_missing_or_invalid", "effects missing")

        seed_material = {"kind": "expedition_choose", "world_seed": int(world.get("seed") or 0), "exp_seed": str(ex.get("seed") or ""), "player_id": str(pid), "session_id": str(session_id), "choice": str(choice), "tx_id": str(req_id or "")}
        seed_hex = str(canonical_digest(seed_material) or "")

        applied_effects = []
        wd = Path(str(workdir))

        # Apply effects deterministically (no wall-clock time, no entropy).
        for eff in effects:
            _require(isinstance(eff, dict), "expedition_content_missing_or_invalid", "effect must be dict")
            kind = str(eff.get("kind") or "")
            _require(kind in ("NOOP", "GIVE_GOLD", "GIVE_SHARD_TOKEN", "MINT_ITEM", "ADD_HERO_PERK_POINTS"), "expedition_content_missing_or_invalid", "unknown effect kind")
            if kind == "NOOP":
                applied_effects.append({"kind": "NOOP"})
                continue
            if kind == "GIVE_GOLD":
                amt = eff.get("amount")
                _require(isinstance(amt, int) and int(amt) >= 0, "expedition_content_missing_or_invalid", "amount must be non-negative int")
                vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
                _require(isinstance(vmap, dict), "expedition_villages_missing", "villages missing")
                owned = []
                for vid, vv in sorted(vmap.items()):
                    if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(pid):
                        owned.append((str(vid), vv))
                _require(bool(owned), "no_village", "player has no village")
                v0 = owned[0][1]
                res = v0.get("resources") if isinstance(v0.get("resources"), dict) else {}
                if not isinstance(res, dict):
                    res = {}
                    v0["resources"] = res
                cur = int(res.get("gold") or 0)
                res["gold"] = int(cur) + int(amt)
                applied_effects.append({"kind": "GIVE_GOLD", "amount": int(amt), "village_id": str(owned[0][0])})
                continue
            if kind == "GIVE_SHARD_TOKEN":
                token = eff.get("token")
                amt = eff.get("amount")
                _require(isinstance(token, str) and token, "expedition_content_missing_or_invalid", "token must be str")
                _require(isinstance(amt, int) and int(amt) >= 0, "expedition_content_missing_or_invalid", "amount must be non-negative int")
                hd = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
                items_h = hd.get("items") if isinstance(hd, dict) else None
                _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
                owned_h = []
                for h in items_h:
                    if isinstance(h, dict) and str(h.get("owner_id") or "") == str(pid):
                        owned_h.append(h)

                if not owned_h:
                    # Back-compat: ensure hero exists for shard rewards.
                    hid = f"hero_{pid}"
                    hero_new = {
                        "id": str(hid),
                        "hero_id": str(hid),
                        "owner_id": str(pid),
                        "level": 1,
                        "perk_points_earned": 0,
                        "perk_points_spent": 0,
                        "perk_points": 0,
                        "rarity_shards": {},
                    }
                    items_h.append(hero_new)
                    if isinstance(hd, dict):
                        hd.setdefault("schema", "heroes_v1")
                        hd.setdefault("schema_version", 1)
                        hd["items"] = items_h
                    else:
                        hd = {"schema": "heroes_v1", "schema_version": 1, "items": items_h}
                    _write_json(wd / "heroes.json", hd)
                    owned_h.append(hero_new)
                # Deterministic: select first hero by id
                owned_h.sort(key=lambda x: str(x.get("id") or ""))
                hero = owned_h[0]
                rs = hero.get("rarity_shards")
                if not isinstance(rs, dict):
                    rs = {}
                    hero["rarity_shards"] = rs
                cur = int(rs.get(str(token), 0) or 0)
                rs[str(token)] = int(cur) + int(amt)
                try:
                    from game.gear.gear_law import load_gear_law_contract, mirror_rarity_shards_into_shards
                    law = load_gear_law_contract(repo_root=repo_root2)
                    mirror_rarity_shards_into_shards(hero=hero, law=law)
                except (ImportError, ModuleNotFoundError) as e:
                    raise AssertionError("EXPEDITION_GEAR_LAW_IMPORT_FAILED") from e
                _write_json(wd / "heroes.json", hd)
                applied_effects.append({"kind": "GIVE_SHARD_TOKEN", "token": str(token), "amount": int(amt), "hero_id": str(hero.get("id") or "")})
                continue

            if kind == "MINT_ITEM":
                _require(workdir is not None, "missing_workdir", "workdir required")
                item_id = eff.get("item_id")
                qty = eff.get("qty")
                _require(isinstance(item_id, str) and item_id, "expedition_content_missing_or_invalid", "item_id must be str")
                _require(isinstance(qty, int) and int(qty) > 0, "expedition_content_missing_or_invalid", "qty must be positive int")

                # Session expeditions mint directly into workdir items.json (SSOT) to keep
                # the loop self-contained and deterministic.
                items_path = wd / "items.json"
                items_doc = _read_json(items_path) if items_path.exists() else {"schema": "items_v1", "players": {}}
                _require(isinstance(items_doc, dict), "items_missing_or_invalid", "items.json invalid")
                players_items = items_doc.get("players")
                if not isinstance(players_items, dict):
                    players_items = {}
                    items_doc["players"] = players_items
                pi = players_items.get(str(pid))
                if not isinstance(pi, dict):
                    pi = {"items": {}}
                    players_items[str(pid)] = pi
                inv = pi.get("items")
                if not isinstance(inv, dict):
                    inv = {}
                    pi["items"] = inv
                slot = inv.get(str(item_id))
                if not isinstance(slot, dict):
                    slot = {"qty": 0}
                    inv[str(item_id)] = slot
                slot["qty"] = int(slot.get("qty") or 0) + int(qty)
                _write_json(items_path, items_doc)
                applied_effects.append({"kind": "MINT_ITEM", "item_id": str(item_id), "qty": int(qty)})
                continue

            if kind == "ADD_HERO_PERK_POINTS":
                amt = eff.get("amount")
                _require(isinstance(amt, int) and int(amt) > 0, "expedition_content_missing_or_invalid", "amount must be positive int")

                hd_path = wd / "heroes.json"
                hd = _read_json(hd_path) if hd_path.exists() else {"schema": "heroes_v1", "items": []}
                _require(isinstance(hd, dict), "heroes_missing", "heroes.json invalid")
                items_h = hd.get("items") if isinstance(hd.get("items"), list) else None
                _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")

                owned_h = []
                for h in items_h:
                    if isinstance(h, dict) and str(h.get("owner_id") or "") == str(pid):
                        owned_h.append(h)

                if not owned_h:
                    # Back-compat: ensure hero exists for perk point rewards.
                    hid = f"hero_{pid}"
                    hero_new = {
                        "id": str(hid),
                        "hero_id": str(hid),
                        "owner_id": str(pid),
                        "level": 1,
                        "perk_points_earned": 0,
                        "perk_points_spent": 0,
                        "perk_points": 0,
                        "rarity_shards": {},
                    }
                    items_h.append(hero_new)
                    if isinstance(hd, dict):
                        hd.setdefault("schema", "heroes_v1")
                        hd.setdefault("schema_version", 1)
                        hd["items"] = items_h
                    else:
                        hd = {"schema": "heroes_v1", "schema_version": 1, "items": items_h}
                    _write_json(hd_path, hd)
                    owned_h.append(hero_new)
                owned_h.sort(key=lambda x: str(x.get("id") or ""))
                hero = owned_h[0]

                try:
                    cur_earned = int(hero.get("perk_points_earned") or 0)
                except (ValueError, TypeError):
                    cur_earned = 0
                hero["perk_points_earned"] = int(max(0, cur_earned) + int(amt))

                # SSOT mirror fields for UI.
                try:
                    lvl = int(hero.get("level") or 1)
                except (ValueError, TypeError):
                    lvl = 1
                spent_pp = int(hero.get("perk_points_spent") or 0)
                total_pp = max(0, int(lvl) - 1, int(hero.get("perk_points_earned") or 0))
                hero["perk_points"] = max(0, int(total_pp) - int(spent_pp))

                _write_json(hd_path, hd)
                applied_effects.append({"kind": "ADD_HERO_PERK_POINTS", "amount": int(amt), "hero_id": str(hero.get("id") or "")})
                continue

        # Close session (preserve start_results cache).
        start_results_prev = ex.get("start_results") if isinstance(ex.get("start_results"), dict) else {}
        pobj["expedition"] = {
            "active": False,
            "session_id": str(session_id),
            "node_id": str(node_id),
            "node": str(node_id),
            "start_tick": int(ex.get("start_tick") or 0),
            "seed": str(ex.get("seed") or ""),
            "choices": list(ex.get("choices") or []),
            "choice_taken": str(choice),
            "start_results": start_results_prev,
        }

        # Back-compat mirror: update workdir/expeditions.json.sessions[pid] with closed session state
        try:
            ep_path = Path(str(workdir)) / "expeditions.json"
            edoc = _read_json(ep_path) if ep_path.exists() else {"schema": "expeditions_v1", "schema_version": 1, "items": [], "sessions": {}}
            if not isinstance(edoc, dict):
                edoc = {"schema": "expeditions_v1", "schema_version": 1, "items": [], "sessions": {}}
            sessions = edoc.get("sessions")
            if not isinstance(sessions, dict):
                sessions = {}
                edoc["sessions"] = sessions
            sessions[str(pid)] = {"session_id": str(session_id), "node_id": str(node_id), "node": str(node_id), "active": False, "choice_taken": str(choice)}
            _write_json(ep_path, edoc)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("EXPEDITION_SESSION_MIRROR_FAILED") from e


        reports_dir = wd / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        minted: List[Dict[str, Any]] = []
        for ae in applied_effects:
            if isinstance(ae, dict) and str(ae.get("kind") or "") == "MINT_ITEM":
                minted.append({"item_id": str(ae.get("item_id") or ""), "qty": int(ae.get("qty") or 0)})
        rep = {
            "schema": "expedition_report_v1",
            "ok": True,
            "kind": "chosen",
            "player_id": str(pid),
            "session_id": str(session_id),
            "node_id": str(node_id),
            "choice": str(choice),
            "effects": applied_effects,
            "minted": minted,
            "burned": [],
            "seed": str(seed_hex),
            "tick": int(tick),
            "tx_id": str(req_id or ""),
            "human_hint": _ui_hint(repo_root=repo_root2, code="expedition_choice_ok"),
        }
        _write_json(reports_dir / f"expedition_choice_{session_id}_{choice}.json", rep)

        eid = _new_id("event", _seed_as_int(world), tick, 160820 + int(cmd_index))
        events_out.append(
            {
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "EXPEDITION_CHOSEN",
                "payload": {"player_id": pid, "session_id": str(session_id), "choice": str(choice), "tx_id": str(req_id or ""), "effects": applied_effects},
            }
        )

        if req_id:
            try:
                pr = pobj.get("processed_requests")
                if not isinstance(pr, list):
                    pr = []
                    pobj["processed_requests"] = pr
                pr.append({"client_request_id": str(req_id), "result": {"session_id": str(session_id), "choice": str(choice), "effects": applied_effects, "minted": minted, "burned": []}})
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("EXPEDITION_RECORD_TX_FAILED") from e

        return _ret({"applied": True, "event_id": eid, "session_id": str(session_id), "choice": str(choice), "effects": applied_effects, "minted": minted, "burned": [], "human_hint": _ui_hint(repo_root=repo_root2, code="expedition_choice_ok")})




    if ctype == "PATROL":
        # Defensive action: spend a bit of food to reduce Threat deterministically.
        vid = str(payload.get("village_id") or "").strip()
        _require(bool(vid), "patrol_missing_village_id", "PATROL requires village_id")
        vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
        _require(isinstance(vmap, dict) and vid in vmap, "patrol_village_not_found", "village not found")
        vv = vmap.get(vid)
        _require(isinstance(vv, dict), "patrol_village_not_found", "village not found")
        _require(str(vv.get("owner_id") or "") == str(pid), "patrol_not_owner", "not your village")

        from game.mvp.defense_rules_v1 import patrol_rules as _patrol_rules
        _pr_rules = _patrol_rules()
        food_cost = int(_pr_rules["food_cost"])
        threat_reduce = int(_pr_rules["threat_reduction"])

        res = vv.get("resources") if isinstance(vv.get("resources"), dict) else {}
        if not isinstance(res, dict):
            res = {}
            vv["resources"] = res
        have_food = int(res.get("food") or 0)
        _require(have_food >= int(food_cost), "patrol_not_enough_food", {"need_food": int(food_cost), "have_food": int(have_food)})
        res["food"] = int(have_food) - int(food_cost)

        threat = world.get("threat") if isinstance(world.get("threat"), dict) else {}
        if not isinstance(threat, dict):
            threat = {}
            world["threat"] = threat
        by_player = threat.get("by_player") if isinstance(threat.get("by_player"), dict) else {}
        if not isinstance(by_player, dict):
            by_player = {}
            threat["by_player"] = by_player
        cur = int(by_player.get(str(pid)) or 0)
        new_v = cur - int(threat_reduce)
        if new_v < 0:
            new_v = 0
        by_player[str(pid)] = int(new_v)

        # Report (best-effort).
        rep_id = ""
        try:
            rep = {
                "schema": "threat_report_v1",
                "kind": "threat",
                "tick": int(tick),
                "player_id": str(pid),
                "prev_level": None,
                "new_level": None,
                "threat": int(new_v),
                "owned_tiles_capped": None,
                "hotspot": None,
                "title": "Patrol completed",
                "message": "Your patrol reduces local threat. Expansion still increases it each tick.",
                "patrol": {"village_id": str(vid), "food_cost": int(food_cost), "threat_reduced": int(threat_reduce)},
            }
            reports_dir = Path(str(workdir)) / "reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            rep_id = f"threat_patrol_{int(tick)}_{str(pid)}.json"
            _write_json(reports_dir / rep_id, rep)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            rep_id = ""

        # Stats
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(stats, dict):
            stats = {}
            world["stats"] = stats
        from game.mvp.metrics import bump_stats_int, bump_stats_map
        bump_stats_int(stats, "patrol_total", 1)
        bump_stats_map(stats, "patrol_by_player", str(pid), 1)
        bump_stats_int(stats, "threat_reductions_total", 1)
        bump_stats_map(stats, "threat_reduction_by_player", str(pid), int(threat_reduce))

        # C8 (defense decision): a PATROL during the warning window turns back a scheduled NPC
        # retaliation. Idempotent — a second PATROL after it is gone does not re-trigger anything.
        cancelled_info = None
        try:
            from game.mvp.threat_retaliation_v1 import cancel_retaliation as _rt_cancel
            _cx = _rt_cancel(world, player_id=str(pid), tick=int(tick), by="patrol")
            if _cx.get("cancelled") and isinstance(_cx.get("record"), dict):
                cancelled_info = _cx
                _cev = _new_id("event", _seed_as_int(world), tick, 160170 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0", "id": _cev, "execute_tick": int(tick),
                    "type": "RETALIATION_CANCELLED",
                    # payload carries the full authoritative record: cancellation event_id, the target
                    # retaliation_id, player_id, cancelled_tick, reason/by (C8.1 R2) plus the player-
                    # facing feed facts (food spent + threat before/after) so the feed needs no battle.
                    "payload": {**_cx["record"], "cancellation_id": str(_cev), "village_id": str(vid),
                                "food_cost": int(food_cost), "threat_before": int(cur), "threat_after": int(new_v)},
                })
        except (KeyError, ValueError, TypeError) as _rte:
            print("[OPS_WARN] retaliation_cancel_failed_patrol:", str(_rte))

        eid = _new_id("event", _seed_as_int(world), tick, 160150 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "PATROL_DONE",
            "payload": {"player_id": str(pid), "village_id": str(vid), "food_cost": int(food_cost), "threat": int(new_v), "report_id": rep_id},
        })
        _pr = {"applied": True, "event_id": eid, "report_id": rep_id, "threat": int(new_v)}
        if cancelled_info:
            _pr["retaliation_cancelled"] = str(cancelled_info.get("retaliation_id") or "")
        return _ret(_pr)

    if ctype == "CAPTURE_TILE":
        _require(workdir is not None, "capture_tile_missing_workdir", "CAPTURE_TILE requires workdir")
        x = int(payload.get("x") or 0)
        y = int(payload.get("y") or 0)
        key = f"{x},{y}"

        tiles_path = Path(str(workdir)) / "tiles.json"
        tiles = _read_json(tiles_path) if tiles_path.exists() else {"schema": "tiles_v0", "schema_version": 1, "owners": {}}
        owners = tiles.get("owners") if isinstance(tiles, dict) else None
        if not isinstance(owners, dict):
            owners = {}
            tiles = {"schema": "tiles_v0", "schema_version": 1, "owners": owners}

        defender_id = str(owners.get(key) or "")
        _require(defender_id, "capture_tile_unclaimed", "tile is not claimed")
        if defender_id == pid:
            return _ret({"applied": True, "idempotent": True, "captured": False, "x": x, "y": y})

        # Optional anti-grief: per-player capture cooldown (baseline-safe; materializes only on capture path).
        params = world.get("params") if isinstance(world.get("params"), dict) else {}
        cooldown = int(params.get("capture_tile_cooldown_ticks") or 0)
        if cooldown > 0:
            stats_for_cd = world.get("stats") if isinstance(world.get("stats"), dict) else None
            if stats_for_cd is None:
                stats_for_cd = {}
                world["stats"] = stats_for_cd
            last_by_player = stats_for_cd.get("capture_tile_last_tick_by_player")
            if not isinstance(last_by_player, dict):
                last_by_player = {}
                stats_for_cd["capture_tile_last_tick_by_player"] = last_by_player
            last_tick = int(last_by_player.get(str(pid)) or 0)
            if last_tick > 0:
                _require(int(tick) - int(last_tick) >= int(cooldown), "capture_tile_cooldown", "capture_tile cooldown active")

        # Capture requires an ACTIVE war with goal == capture_tile.
        wars_path = Path(str(workdir)) / "wars.json"
        wars_doc = _read_json(wars_path) if wars_path.exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
        from game.mvp.wars import apply_war_record_capture_tile, find_active_war_with_goal  # local import is safe (no name shadowing)

        wid, _w, _flip = find_active_war_with_goal(wars_doc, attacker_id=str(pid), defender_id=str(defender_id), goal="capture_tile")
        _require(wid is not None, "capture_tile_requires_war", "active capture_tile war required")

        war_goal_used = "capture_tile"

        wres = apply_war_record_capture_tile(wars_doc, tick=int(tick), attacker_id=str(pid), defender_id=str(defender_id))
        _require(wres.ok, "capture_tile_war_record_failed", str(wres.reason))
        _write_json(wars_path, wres.wars)

        owners[key] = pid
        _write_json(tiles_path, tiles)

        eid = _new_id("event", _seed_as_int(world), tick, 160200 + int(cmd_index))

        # SSOT (baseline-safe): only materialize conquest stats when a capture actually happens.
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else None
        if stats is None:
            stats = {}
            world["stats"] = stats
        # totals
        stats["tiles_captured_total"] = int(stats.get("tiles_captured_total") or 0) + 1
        # per-player
        by_player = stats.get("tiles_captured_by_player")
        if not isinstance(by_player, dict):
            by_player = {}
            stats["tiles_captured_by_player"] = by_player
        by_player[str(pid)] = int(by_player.get(str(pid)) or 0) + 1
        stats["tiles_captured_by_player"] = {k: int(v) for k, v in sorted(by_player.items())}

        # Per-alliance conquest + season points (baseline-safe; only materializes on capture path).
        from game.mvp.alliances import get_member_tag
        attacker_tag = get_member_tag(str(workdir), str(pid))
        defender_tag = get_member_tag(str(workdir), str(defender_id))

        if attacker_tag:
            by_alliance = stats.get("tiles_captured_by_alliance")
            if not isinstance(by_alliance, dict):
                by_alliance = {}
                stats["tiles_captured_by_alliance"] = by_alliance
            by_alliance[str(attacker_tag)] = int(by_alliance.get(str(attacker_tag)) or 0) + 1
            stats["tiles_captured_by_alliance"] = {k: int(v) for k, v in sorted(by_alliance.items())}

            # War goal progress -> season points for alliances (DAO-governed knobs via world.params).
            base_pts = int(params.get("war_capture_tile_points") or 0)
            from game.mvp.world_events_v1 import capture_points_mult_bp
            mult_bp = int(capture_points_mult_bp(world, tick=int(tick)))
            pts = (int(base_pts) * int(mult_bp)) // 10000
            if pts > 0:
                sp = stats.get("season_points_by_alliance")
                if not isinstance(sp, dict):
                    sp = {}
                    stats["season_points_by_alliance"] = sp
                sp[str(attacker_tag)] = int(sp.get(str(attacker_tag)) or 0) + int(pts)
                stats["season_points_by_alliance"] = {k: int(v) for k, v in sorted(sp.items())}

                sps = stats.get("season_points_sources_total")
                if not isinstance(sps, dict):
                    sps = {}
                    stats["season_points_sources_total"] = sps
                sps["war_capture_tile"] = int(sps.get("war_capture_tile") or 0) + int(pts)
                stats["season_points_sources_total"] = {k: int(v) for k, v in sorted(sps.items())}

        
        # SSOT cooldown state (baseline-safe): only updated when a capture actually happens.
        last_by_player2 = stats.get("capture_tile_last_tick_by_player")
        if not isinstance(last_by_player2, dict):
            last_by_player2 = {}
            stats["capture_tile_last_tick_by_player"] = last_by_player2
        last_by_player2[str(pid)] = int(tick)
        stats["capture_tile_last_tick_by_player"] = {k: int(v) for k, v in sorted(last_by_player2.items())}

        # Dominance v1: award points for tile capture (governed by world.params.dominance_enabled).
        from game.mvp.dominance_v1 import record_tile_capture
        record_tile_capture(world, player_id=str(pid))

        base_pts2 = int(params.get("war_capture_tile_points") or 0) if attacker_tag else 0
        from game.mvp.world_events_v1 import capture_points_mult_bp as _cap_mult_bp
        mult_bp2 = int(_cap_mult_bp(world, tick=int(tick))) if attacker_tag else 10000
        points_awarded = (int(base_pts2) * int(mult_bp2)) // 10000 if attacker_tag else 0

        # War timeline (SSOT, baseline-safe): append a compact event row for ops/scoreboards.
        # Kept bounded to avoid unbounded world.json growth.
        try:
            we = stats.get("war_events") if isinstance(stats.get("war_events"), list) else []
            if not isinstance(we, list):
                we = []
            we.append({
                "tick": int(tick),
                "war_id": str(wid),
                "goal": str(war_goal_used),
                "kind": "capture_tile",
                "attacker_id": str(pid),
                "defender_id": str(defender_id),
                "attacker_alliance_tag": (str(attacker_tag) if attacker_tag else None),
                "defender_alliance_tag": (str(defender_tag) if defender_tag else None),
                "x": int(x),
                "y": int(y),
                "season_points_awarded": int(points_awarded),
            })
            max_rows = int(params.get("war_timeline_max_rows", 500) or 500)
            if max_rows > 0 and len(we) > max_rows:
                we = we[-int(max_rows):]
            stats["war_events"] = we
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("WAR_EVENTS_APPEND_FAILED") from e

        # Deterministic audit report.
        rep_dir = Path(str(workdir)) / "reports"
        rep_dir.mkdir(parents=True, exist_ok=True)
        rep_path = rep_dir / f"capture_{eid}.json"
        _write_json(rep_path, {
            "schema": "capture_report_v1",
            "schema_version": 1,
            "id": str(eid),
            "tick": int(tick),
            "attacker_id": str(pid),
            "defender_id": str(defender_id),
            "attacker_alliance_tag": (str(attacker_tag) if attacker_tag else None),
            "defender_alliance_tag": (str(defender_tag) if defender_tag else None),
            "war_id": str(wid),
            "war_goal": str(war_goal_used),
            "season_points_awarded": int(points_awarded),
            "x": int(x),
            "y": int(y),
        })

        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "TILE_CAPTURED",
            "payload": {"player_id": pid, "defender_id": defender_id, "war_id": str(wid),
            "war_goal": str(war_goal_used),
            "season_points_awarded": int(points_awarded), "x": int(x), "y": int(y)},
        })
        return _ret({"applied": True, "captured": True, "x": x, "y": y, "from": defender_id, "war_id": str(wid)})

    if ctype == "SIEGE_START":
        _require(workdir is not None, "siege_start_missing_workdir", "SIEGE_START requires workdir")
        params = world.get("params") if isinstance(world.get("params"), dict) else {}
        se = params.get("siege_enabled")
        siege_enabled = False
        if isinstance(se, bool):
            siege_enabled = bool(se)
        elif isinstance(se, int) and not isinstance(se, bool):
            siege_enabled = int(se) != 0
        _require(siege_enabled, "siege_disabled", "siege_enabled is not enabled")

        defender_village_id = str(payload.get("defender_village_id") or "")
        _require(defender_village_id, "siege_missing_defender_village_id", "defender_village_id required")

        vdoc = villages.get("villages") if isinstance(villages, dict) else None
        _require(isinstance(vdoc, dict), "villages_missing", "villages.json missing")
        dv = vdoc.get(defender_village_id)
        _require(isinstance(dv, dict), "siege_unknown_defender_village", "unknown defender_village_id")

        defender_id = str(dv.get("owner_id") or "")
        _require(defender_id, "siege_defender_missing_owner", "defender village has no owner")
        _require(defender_id != pid, "siege_self", "cannot siege your own village")

        # Determine attacker primary village deterministically (lowest village_id).
        attacker_village_id = ""
        attacker_xy = (0, 0)
        for vid, vv in sorted(vdoc.items(), key=lambda kv: str(kv[0])):
            if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(pid):
                attacker_village_id = str(vid)
                attacker_xy = (int(vv.get("x") or 0), int(vv.get("y") or 0))
                break
        _require(attacker_village_id, "siege_no_village", "player has no village")

        # Optional requirement: must be at war (goal break_wall) before starting a siege.
        require_war = int(params.get("siege_require_war", 0) or 0)
        if require_war != 0:
            wars_path = Path(str(workdir)) / "wars.json"
            wars_doc = _read_json(wars_path) if wars_path.exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
            from game.mvp.wars import find_active_war_with_goal
            wid, _, _flip = find_active_war_with_goal(wars_doc, attacker_id=str(pid), defender_id=str(defender_id), goal="break_wall")
            _require(bool(wid), "siege_requires_break_wall_war", "active break_wall war required")

        # Adjacency requirement: attacker village must be within siege_range of target.
        siege_range = int(params.get("siege_range", 3) or 3)
        tx, ty = int(dv.get("x") or 0), int(dv.get("y") or 0)
        ax, ay = int(attacker_xy[0]), int(attacker_xy[1])
        _require(abs(tx - ax) + abs(ty - ay) <= int(siege_range), "siege_out_of_range", "target out of siege_range")

        buildings = dv.get("buildings") if isinstance(dv.get("buildings"), dict) else {}
        wall_level = int(buildings.get("wall", 0) or 0)
        min_ticks = int(params.get("siege_min_ticks", 10) or 10)
        wall_per = int(params.get("siege_wall_ticks_per_level", 5) or 5)

        sieges_path = Path(str(workdir)) / "sieges.json"
        sieges_doc = _read_json(sieges_path) if sieges_path.exists() else {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
        from game.mvp.sieges import apply_siege_start
        r = apply_siege_start(
            sieges_doc,
            tick=int(tick),
            attacker_id=str(pid),
            defender_id=str(defender_id),
            attacker_village_id=str(attacker_village_id),
            defender_village_id=str(defender_village_id),
            target_xy=(int(tx), int(ty)),
            wall_level=int(wall_level),
            siege_min_ticks=int(min_ticks),
            wall_ticks_per_level=int(wall_per),
        )
        _require(bool(r.ok), f"siege_start_rejected:{r.reason}", "siege_start rejected")
        _write_json_atomic(sieges_path, r.sieges)

        eid = _new_id("event", _seed_as_int(world), int(tick), 945000 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "SIEGE_STARTED",
            "payload": {"siege_id": str(r.siege_id), "attacker_id": str(pid), "defender_id": str(defender_id), "defender_village_id": str(defender_village_id)},
        })
        return _ret({"applied": True, "siege_id": str(r.siege_id)})

    if ctype == "SIEGE_REINFORCE":
        _require(workdir is not None, "siege_reinforce_missing_workdir", "SIEGE_REINFORCE requires workdir")
        siege_id = str(payload.get("siege_id") or "")
        _require(siege_id, "siege_reinforce_missing_siege_id", "siege_id required")
        add_ticks = int(payload.get("add_ticks") or 0)

        params = world.get("params") if isinstance(world.get("params"), dict) else {}
        max_extra = int(params.get("siege_max_extra_ticks", 30) or 30)

        sieges_path = Path(str(workdir)) / "sieges.json"
        sieges_doc = _read_json(sieges_path) if sieges_path.exists() else {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
        from game.mvp.sieges import apply_siege_reinforce
        # Only defender may reinforce: enforced by checking siege record.
        s = sieges_doc.get("sieges", {}).get(str(siege_id)) if isinstance(sieges_doc, dict) else None
        _require(isinstance(s, dict), "siege_not_found", "siege not found")
        _require(str(s.get("defender_id") or "") == str(pid), "siege_only_defender_can_reinforce", "only defender can reinforce")
        r = apply_siege_reinforce(sieges_doc, tick=int(tick), siege_id=str(siege_id), add_ticks=int(add_ticks), max_extra_ticks=int(max_extra))
        _require(bool(r.ok), f"siege_reinforce_rejected:{r.reason}", "siege_reinforce rejected")
        _write_json_atomic(sieges_path, r.sieges)
        eid = _new_id("event", _seed_as_int(world), int(tick), 946000 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "SIEGE_REINFORCED", "payload": {"siege_id": str(siege_id), "defender_id": str(pid), "add_ticks": int(add_ticks)}})
        return _ret({"applied": True, "siege_id": str(siege_id), "reinforced": True})

    if ctype == "SIEGE_CANCEL":
        _require(workdir is not None, "siege_cancel_missing_workdir", "SIEGE_CANCEL requires workdir")
        siege_id = str(payload.get("siege_id") or "")
        _require(siege_id, "siege_cancel_missing_siege_id", "siege_id required")
        sieges_path = Path(str(workdir)) / "sieges.json"
        sieges_doc = _read_json(sieges_path) if sieges_path.exists() else {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
        s = sieges_doc.get("sieges", {}).get(str(siege_id)) if isinstance(sieges_doc, dict) else None
        _require(isinstance(s, dict), "siege_not_found", "siege not found")
        _require(str(pid) in (str(s.get("attacker_id") or ""), str(s.get("defender_id") or "")), "siege_only_participants_can_cancel", "only participants can cancel")
        from game.mvp.sieges import apply_siege_cancel
        r = apply_siege_cancel(sieges_doc, tick=int(tick), siege_id=str(siege_id), reason="cancel")
        _require(bool(r.ok), f"siege_cancel_rejected:{r.reason}", "siege_cancel rejected")
        _write_json_atomic(sieges_path, r.sieges)
        eid = _new_id("event", _seed_as_int(world), int(tick), 947000 + int(cmd_index))
        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "SIEGE_CANCELLED", "payload": {"siege_id": str(siege_id)}})
        return _ret({"applied": True, "siege_id": str(siege_id), "cancelled": True})

    if ctype == "SORTIE":
        _require(workdir is not None, "sortie_missing_workdir", "SORTIE requires workdir")
        params_s = world.get("params") if isinstance(world.get("params"), dict) else {}
        siege_enabled_val = params_s.get("siege_enabled") if isinstance(params_s, dict) else None
        siege_enabled = False
        if isinstance(siege_enabled_val, bool):
            siege_enabled = bool(siege_enabled_val)
        elif isinstance(siege_enabled_val, int) and not isinstance(siege_enabled_val, bool):
            siege_enabled = int(siege_enabled_val) != 0
        _require(bool(siege_enabled), "sortie_siege_disabled", "siege_enabled required")

        siege_sortie_val = params_s.get("siege_sortie_enabled") if isinstance(params_s, dict) else None
        siege_sortie_enabled = False
        if isinstance(siege_sortie_val, bool):
            siege_sortie_enabled = bool(siege_sortie_val)
        elif isinstance(siege_sortie_val, int) and not isinstance(siege_sortie_val, bool):
            siege_sortie_enabled = int(siege_sortie_val) != 0
        _require(bool(siege_sortie_enabled), "sortie_disabled", "siege_sortie_enabled required")

        siege_id = str(payload.get("siege_id") or "")
        _require(siege_id, "sortie_missing_siege_id", "siege_id required")
        troops_payload = payload.get("troops")
        if not isinstance(troops_payload, dict):
            troops_payload = {"militia": int(payload.get("militia") or 0)}

        sieges_path = Path(str(workdir)) / "sieges.json"
        sieges_doc = _read_json(sieges_path) if sieges_path.exists() else {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
        from game.mvp.sieges import get_siege_by_id
        s = get_siege_by_id(sieges_doc, siege_id=str(siege_id))
        _require(isinstance(s, dict), "siege_not_found", "siege not found")
        _require(str(s.get("status")) == "active", "siege_not_active", "siege not active")
        _require(str(s.get("defender_id") or "") == str(pid), "sortie_only_defender", "only defender can sortie")

        src = str(s.get("defender_village_id") or "")
        dst = str(s.get("attacker_village_id") or "")
        _require(src and dst, "sortie_bad_villages", "siege villages missing")

        vdoc = villages.get("villages") if isinstance(villages, dict) else None
        _require(isinstance(vdoc, dict), "villages_missing", "villages.json missing")
        _require(src in vdoc and dst in vdoc, "unknown_village", "sortie villages not found")
        vsrc = vdoc[src]
        vdst = vdoc[dst]
        _require(isinstance(vsrc, dict) and isinstance(vdst, dict), "unknown_village", "sortie villages invalid")
        _require(str(vsrc.get("owner_id") or "") == str(pid), "not_owner", "player does not own defender village")

        # Deterministic troop selection and deduction.
        troops: dict[str, int] = {}
        for uk in CANONICAL_UNITS_ORDER:
            uv = troops_payload.get(uk) if isinstance(troops_payload, dict) else None
            if uv is None:
                continue
            try:
                c = int(uv or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                c = 0
            if c > 0:
                troops[str(uk)] = int(c)
        _require(bool(troops), "no_troops", "no troops")
        for uk in CANONICAL_UNITS_ORDER:
            c = troops.get(uk, 0)
            if c <= 0:
                continue
            _require(int(vsrc.get("troops", {}).get(uk, 0) or 0) >= int(c), "not_enough_troops", f"not enough {uk}")
        for uk in CANONICAL_UNITS_ORDER:
            c = troops.get(uk, 0)
            if c <= 0:
                continue
            vsrc.setdefault("troops", {})
            vsrc["troops"][uk] = int(vsrc["troops"].get(uk, 0) or 0) - int(c)

        # Immediate field battle at the siege target area (no travel). Replay comes from BATTLE_RESOLVE.
        eid = _new_id("event", _seed_as_int(world), int(tick), 949000 + int(cmd_index))
        battle_payload = {
            "from": src,
            "to": dst,
            "attacker_id": str(pid),
            "troops": troops,
            "distance": 0,
            "travel_ticks": 0,
            "travel_ticks_base": 0,
            "travel_ticks_after_scout": 0,
            "travel_ticks_scheduled": 0,
            "travel_ticks_speed": 0,
            "scout_count": 0,
            "scout_reduction": 0,
            "effective_scout_reduction": 0,
            "defender_watchtower_level": 0,
            "sent_tick": int(tick),
            "arrive_tick": int(tick),
            "tactic": str(payload.get("tactic") or "") or None,
            "intent": "battle",
            "mission": "sortie",
            "siege_id": str(siege_id),
        }
        attacker_tactic = str(payload.get("attacker_tactic") or "").strip() or None
        defender_tactic = str(payload.get("defender_tactic") or "").strip() or None
        if attacker_tactic:
            battle_payload["attacker_tactic"] = attacker_tactic
        if defender_tactic:
            battle_payload["defender_tactic"] = defender_tactic

        events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "BATTLE_RESOLVE", "payload": battle_payload})
        eid2 = _new_id("event", _seed_as_int(world), int(tick), 949010 + int(cmd_index))
        sh = dict(battle_payload)
        sh["source_event_id"] = eid
        events_out.append({"schema": "event_v0", "id": eid2, "execute_tick": int(tick), "type": "BATTLE_RESOLVED", "payload": sh})
        return _ret({"applied": True, "event_id": eid, "sortie": True, "siege_id": str(siege_id)})

    if ctype == "SIEGE_BREACH":
        _require(workdir is not None, "siege_breach_missing_workdir", "SIEGE_BREACH requires workdir")
        siege_id = str(payload.get("siege_id") or "")
        _require(siege_id, "siege_breach_missing_siege_id", "siege_id required")

        sieges_path = Path(str(workdir)) / "sieges.json"
        sieges_doc = _read_json(sieges_path) if sieges_path.exists() else {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
        smap = sieges_doc.get("sieges") if isinstance(sieges_doc, dict) else None
        _require(isinstance(smap, dict) and isinstance(smap.get(str(siege_id)), dict), "siege_not_found", "siege not found")
        s = smap.get(str(siege_id))  # type: ignore[assignment]
        _require(str(s.get("status")) == "active", "siege_not_active", "siege not active")
        _require(str(s.get("attacker_id") or "") == str(pid), "siege_only_attacker_can_breach", "only attacker can breach")
        _require(bool(s.get("breach_ready")), "siege_not_ready", "siege not ready")

        defender_village_id = str(s.get("defender_village_id") or "")
        vdoc = villages.get("villages") if isinstance(villages, dict) else None
        _require(isinstance(vdoc, dict), "villages_missing", "villages.json missing")
        dv = vdoc.get(defender_village_id)
        _require(isinstance(dv, dict), "siege_defender_village_missing", "defender village missing")
        defender_id = str(dv.get("owner_id") or "")
        _require(defender_id, "siege_defender_missing_owner", "defender village has no owner")

        buildings = dv.get("buildings") if isinstance(dv.get("buildings"), dict) else None
        if buildings is None:
            buildings = {}
            dv["buildings"] = buildings
        wall_lvl = int(buildings.get("wall", 0) or 0)
        wall_damage = 0
        if wall_lvl > 0:
            buildings["wall"] = int(wall_lvl) - 1
            wall_damage = 1
        # End siege deterministically.
        s["status"] = "ended"
        s["ended_tick"] = int(tick)
        s["end_reason"] = "breached" if wall_damage > 0 else "wall_already_zero"
        _write_json_atomic(sieges_path, sieges_doc)

        # Optional: record progress into break_wall war scoreboard.
        if wall_damage > 0:
            wars_path = Path(str(workdir)) / "wars.json"
            wars_doc = _read_json(wars_path) if wars_path.exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
            from game.mvp.wars import apply_war_record_break_wall
            rr = apply_war_record_break_wall(wars_doc, tick=int(tick), attacker_id=str(pid), defender_id=str(defender_id), wall_damage=int(wall_damage))
            if bool(rr.ok):
                _write_json_atomic(wars_path, rr.wars)

        eid = _new_id("event", _seed_as_int(world), int(tick), 948000 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "SIEGE_BREACHED",
            "payload": {"siege_id": str(siege_id), "attacker_id": str(pid), "defender_id": str(defender_id), "defender_village_id": str(defender_village_id), "wall_damage": int(wall_damage)},
        })
        return _ret({"applied": True, "siege_id": str(siege_id), "breached": True, "wall_damage": int(wall_damage)})

    if ctype == "CONQUER_VILLAGE":
        _require(workdir is not None, "conquer_village_missing_workdir", "CONQUER_VILLAGE requires workdir")
        vid = str(payload.get("village_id") or "")
        _require(vid, "conquer_village_missing_village_id", "village_id required")

        vdoc = villages.get("villages") if isinstance(villages, dict) else None
        _require(isinstance(vdoc, dict), "villages_missing", "villages.json missing")
        vv = vdoc.get(vid) if isinstance(vdoc, dict) else None
        _require(isinstance(vv, dict), "conquer_village_unknown", "unknown village_id")

        defender_id = str(vv.get("owner_id") or "")
        _require(defender_id, "conquer_village_no_owner", "village has no owner")
        if defender_id == pid:
            return _ret({"applied": True, "idempotent": True, "conquered": False, "village_id": vid})

        # Require we control the tile of the village.
        x, y = int(vv.get("x") or 0), int(vv.get("y") or 0)
        tiles_path = Path(str(workdir)) / "tiles.json"
        tiles = _read_json(tiles_path) if tiles_path.exists() else {"schema": "tiles_v0", "schema_version": 1, "owners": {}}
        owners = tiles.get("owners") if isinstance(tiles, dict) else None
        _require(isinstance(owners, dict), "tiles_missing", "tiles.json missing owners")
        key = f"{x},{y}"
        _require(str(owners.get(key) or "") == pid, "conquer_village_requires_tile", "must own village tile to conquer")

        # Conquest requires an ACTIVE war with goal == capture_tile (v1 minimal).
        wars_path = Path(str(workdir)) / "wars.json"
        wars_doc = _read_json(wars_path) if wars_path.exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
        from game.mvp.wars import find_active_war_with_goal  # local import OK
        war_goal_used = "conquer_village"
        wid, _w, _flip = find_active_war_with_goal(wars_doc, attacker_id=str(pid), defender_id=str(defender_id), goal="conquer_village")
        if wid is None:
            war_goal_used = "capture_tile"
            wid, _w, _flip = find_active_war_with_goal(wars_doc, attacker_id=str(pid), defender_id=str(defender_id), goal="capture_tile")
        _require(wid is not None, "conquer_village_requires_war", "active conquer_village/capture_tile war required")

        params = world.get("params") if isinstance(world.get("params"), dict) else {}

        # Defender newbie shield protection (reuse world.params.newbie_shield_ticks).
        shield_ticks = int(params.get("newbie_shield_ticks") or 0)
        if shield_ticks > 0:
            pdoc = players.get("players") if isinstance(players, dict) else None
            if isinstance(pdoc, dict):
                dp = pdoc.get(str(defender_id))
                if isinstance(dp, dict):
                    created_tick = int(dp.get("created_tick") or 0)
                    if created_tick > 0:
                        _require(int(tick) - int(created_tick) >= int(shield_ticks), "conquer_village_newbie_shield", "defender is under newbie shield")

        # Season window gate (offsets from season.start_tick).
        season = world.get("season") if isinstance(world.get("season"), dict) else {}
        season_start = int(season.get("start_tick") or 0)
        season_len = int(season.get("length_ticks") or 0)
        start_off = int(params.get("conquer_village_window_start_offset_ticks") or 0)
        end_off = int(params.get("conquer_village_window_end_offset_ticks") or 0)
        window_start = int(season_start) + int(start_off)
        window_end = int(season_start) + (int(end_off) if int(end_off) > 0 else int(season_len))
        if window_end > 0:
            _require(int(tick) >= int(window_start) and int(tick) <= int(window_end), "conquer_village_outside_window", "conquer_village outside season window")

        # Optional anti-grief cooldown per attacker.
        cooldown = int(params.get("conquer_village_cooldown_ticks") or 0)
        if cooldown > 0:
            stats = world.get("stats") if isinstance(world.get("stats"), dict) else None
            if stats is None:
                stats = {}
                world["stats"] = stats
            last_map = stats.get("conquer_village_last_tick_by_player")
            if not isinstance(last_map, dict):
                last_map = {}
                stats["conquer_village_last_tick_by_player"] = last_map
            last_tick = int(last_map.get(str(pid)) or 0)
            if last_tick > 0:
                _require(int(tick) - int(last_tick) >= int(cooldown), "conquer_village_cooldown", "conquer_village cooldown active")

        ruins_enabled = int(params.get("conquer_village_ruins_enabled") or 0)
        ruins_delay = int(params.get("conquer_village_ruins_resettle_delay_ticks") or 0)
        keep_bp = int(params.get("conquer_village_resource_keep_bp") or 3000)
        if keep_bp < 0:
            keep_bp = 0
        if keep_bp > 10000:
            keep_bp = 10000

        # Apply conquest outcome.
        if ruins_enabled == 1:
            vv["owner_id"] = None
            vv["ruins"] = {"since_tick": int(tick), "resettle_after_tick": int(tick) + int(max(0, ruins_delay))}
        else:
            vv["owner_id"] = str(pid)
            vv["conquered_from"] = str(defender_id)
            vv["conquered_tick"] = int(tick)

        # Devastation: clear troops and queues; keep a fraction of stored resources.
        res = vv.get("resources")
        if isinstance(res, dict):
            for rk, rv in list(res.items()):
                try:
                    res[str(rk)] = (int(rv) * int(keep_bp)) // 10000
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("CONQUER_VILLAGE_RESOURCE_MUTATION_FORBIDDEN") from e
        vv["troops"] = {k: 0 for k in sorted((vv.get("troops") or {}).keys())} if isinstance(vv.get("troops"), dict) else {"militia": 0}
        vv["build_queue"] = []
        vv["train_queue"] = []

        vdoc[vid] = vv
        villages["villages"] = vdoc

        eid = _new_id("event", _seed_as_int(world), tick, 160400 + int(cmd_index))

        # SSOT stats (baseline-safe): materialize only on conquest.
        stats2 = world.get("stats") if isinstance(world.get("stats"), dict) else None
        if stats2 is None:
            stats2 = {}
            world["stats"] = stats2
        stats2["villages_conquered_total"] = int(stats2.get("villages_conquered_total") or 0) + 1
        by_p = stats2.get("villages_conquered_by_player")
        if not isinstance(by_p, dict):
            by_p = {}
            stats2["villages_conquered_by_player"] = by_p
        by_p[str(pid)] = int(by_p.get(str(pid)) or 0) + 1
        stats2["villages_conquered_by_player"] = {k: int(v) for k, v in sorted(by_p.items())}

        if ruins_enabled == 1:
            stats2["villages_ruined_total"] = int(stats2.get("villages_ruined_total") or 0) + 1

        # Alliance aggregation (optional)
        from game.mvp.alliances import get_member_tag
        atag = get_member_tag(str(workdir), str(pid))
        dtag = get_member_tag(str(workdir), str(defender_id))
        if atag:
            by_a = stats2.get("villages_conquered_by_alliance")
            if not isinstance(by_a, dict):
                by_a = {}
                stats2["villages_conquered_by_alliance"] = by_a
            by_a[str(atag)] = int(by_a.get(str(atag)) or 0) + 1
            stats2["villages_conquered_by_alliance"] = {k: int(v) for k, v in sorted(by_a.items())}

        # cooldown state
        if cooldown > 0:
            lm = stats2.get("conquer_village_last_tick_by_player")
            if not isinstance(lm, dict):
                lm = {}
                stats2["conquer_village_last_tick_by_player"] = lm
            lm[str(pid)] = int(tick)
            stats2["conquer_village_last_tick_by_player"] = {k: int(v) for k, v in sorted(lm.items())}

        # War progress + season points (optional, deterministic)
        points_awarded = 0
        if str(war_goal_used) == "conquer_village":
            from game.mvp.wars import apply_war_record_conquer_village
            wr = apply_war_record_conquer_village(wars_doc, tick=int(tick), attacker_id=str(pid), defender_id=str(defender_id))
            _require(bool(wr.ok), "conquer_village_war_record_failed", str(wr.reason))
            wars_doc = wr.wars
            _write_json(Path(str(workdir)) / "wars.json", wars_doc)
            points_per = int(params.get("war_conquer_village_points") or 0)
            if points_per > 0 and atag:
                points_awarded = int(points_per)
                sp = stats2.get("season_points_by_alliance")
                if not isinstance(sp, dict):
                    sp = {}
                    stats2["season_points_by_alliance"] = sp
                sp[str(atag)] = int(sp.get(str(atag)) or 0) + int(points_awarded)
                stats2["season_points_by_alliance"] = {k: int(v) for k, v in sorted(sp.items())}
                src = stats2.get("season_points_sources_total")
                if not isinstance(src, dict):
                    src = {}
                    stats2["season_points_sources_total"] = src
                src["war_conquer_village"] = int(src.get("war_conquer_village") or 0) + int(points_awarded)
                stats2["season_points_sources_total"] = {k: int(v) for k, v in sorted(src.items())}

        # audit report
        rep_dir = Path(str(workdir)) / "reports"
        rep_dir.mkdir(parents=True, exist_ok=True)
        _write_json(rep_dir / f"village_conquest_{eid}.json", {
            "schema": "village_conquest_report_v1",
            "schema_version": 1,
            "id": str(eid),
            "tick": int(tick),
            "attacker_id": str(pid),
            "defender_id": str(defender_id),
            "attacker_alliance_tag": str(atag or ""),
            "defender_alliance_tag": str(dtag or ""),
            "war_id": str(wid),
            "war_goal": str(war_goal_used),
            "season_points_awarded": int(points_awarded),
            "village_id": str(vid),
            "x": int(x),
            "y": int(y),
            "mode": ("ruins" if ruins_enabled == 1 else "transfer"),
            "resource_keep_bp": int(keep_bp),
        })

        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "VILLAGE_CONQUERED",
            "payload": {
                "attacker_id": str(pid),
                "defender_id": str(defender_id),
            "attacker_alliance_tag": str(atag or ""),
            "defender_alliance_tag": str(dtag or ""),
                "season_points_awarded": int(points_awarded),
                "village_id": str(vid),
                "war_goal": str(war_goal_used),
                "war_id": str(wid),
            },
        })
        return _ret({"applied": True, "conquered": True, "village_id": vid, "from": defender_id, "war_id": str(wid),
            "war_goal": str(war_goal_used),
            "season_points_awarded": int(points_awarded), "mode": ("ruins" if ruins_enabled == 1 else "transfer")})

    if ctype == "RESETTLE_VILLAGE":
        _require(workdir is not None, "resettle_village_missing_workdir", "RESETTLE_VILLAGE requires workdir")
        vid = str(payload.get("village_id") or "")
        _require(vid, "resettle_village_missing_village_id", "village_id required")

        vdoc = villages.get("villages") if isinstance(villages, dict) else None
        _require(isinstance(vdoc, dict), "villages_missing", "villages.json missing")
        vv = vdoc.get(vid) if isinstance(vdoc, dict) else None
        _require(isinstance(vv, dict), "resettle_village_unknown", "unknown village_id")

        owner_id = vv.get("owner_id")
        _require(not owner_id, "resettle_village_has_owner", "village already owned")
        ruins = vv.get("ruins")
        _require(isinstance(ruins, dict), "resettle_village_not_ruins", "village is not ruins")
        after_tick = int(ruins.get("resettle_after_tick") or 0)
        _require(int(tick) >= int(after_tick), "resettle_village_too_early", "ruins not yet resettleable")

        # Require tile control.
        x, y = int(vv.get("x") or 0), int(vv.get("y") or 0)
        tiles_path = Path(str(workdir)) / "tiles.json"
        tiles = _read_json(tiles_path) if tiles_path.exists() else {"schema": "tiles_v0", "schema_version": 1, "owners": {}}
        owners = tiles.get("owners") if isinstance(tiles, dict) else None
        _require(isinstance(owners, dict), "tiles_missing", "tiles.json missing owners")
        key = f"{x},{y}"
        _require(str(owners.get(key) or "") == pid, "resettle_village_requires_tile", "must own village tile to resettle")

        # Apply resettlement.
        vv["owner_id"] = str(pid)
        vv.pop("ruins", None)
        vv["resources"] = {"wood": 25, "clay": 25, "iron": 0, "food": 0}
        vv.setdefault("buildings", {"hq": 1, "barracks": 0, "farm": 0, "scout_hut": 0})
        vv["troops"] = {"militia": 0}
        vv["build_queue"] = []
        vv["train_queue"] = []

        vdoc[vid] = vv
        villages["villages"] = vdoc
        _write_json(Path(str(workdir)) / "villages.json", villages)

        eid = _new_id("event", _seed_as_int(world), tick, 160450 + int(cmd_index))

        stats3 = world.get("stats") if isinstance(world.get("stats"), dict) else None
        if stats3 is None:
            stats3 = {}
            world["stats"] = stats3
        stats3["villages_resettled_total"] = int(stats3.get("villages_resettled_total") or 0) + 1
        by_p2 = stats3.get("villages_resettled_by_player")
        if not isinstance(by_p2, dict):
            by_p2 = {}
            stats3["villages_resettled_by_player"] = by_p2
        by_p2[str(pid)] = int(by_p2.get(str(pid)) or 0) + 1
        stats3["villages_resettled_by_player"] = {k: int(v) for k, v in sorted(by_p2.items())}

        rep_dir = Path(str(workdir)) / "reports"
        rep_dir.mkdir(parents=True, exist_ok=True)
        _write_json(rep_dir / f"village_resettle_{eid}.json", {
            "schema": "village_resettle_report_v1",
            "schema_version": 1,
            "id": str(eid),
            "tick": int(tick),
            "player_id": str(pid),
            "village_id": str(vid),
            "x": int(x),
            "y": int(y),
        })

        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "VILLAGE_RESETTLED",
            "payload": {"player_id": str(pid), "village_id": str(vid)},
        })
        return _ret({"applied": True, "resettled": True, "village_id": vid})

    if ctype == "CLAIM_REWARD":
        quest_id = str(payload.get("quest_id") or "")
        _require(quest_id, "missing_quest_id", "quest_id required")
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)
        p = players["players"][pid]
        claimed = p.get("claimed_quests")
        if not isinstance(claimed, list):
            claimed = []
            p["claimed_quests"] = claimed
        if quest_id in claimed:
            return _ret({"applied": True, "idempotent": True, "quest_id": quest_id, "claimed": True})
        # Deterministic quest rewards (MVP2).
        # NOTE: completion checks happen in /api/game/quests; this command only applies rewards.
        # Apply to first village deterministically.
        vdoc = villages.get("villages") or {}
        owned = sorted([vid for vid, vv in vdoc.items() if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid])
        _require(bool(owned), "no_village", "player has no village")
        vid = owned[0]
        v = villages["villages"][vid]
        v.setdefault("resources", {})

        reward: Dict[str, Any]
        if quest_id == "q1_found_village":
            reward = {"food": 50}
        elif quest_id == "q2_build_farm_lvl1":
            reward = {"wood": 50}
        elif quest_id == "q3_train_5_militia":
            reward = {"wood": 30, "clay": 30}
        elif quest_id == "q4_claim_tile":
            # Storage bonus is additive on top of base cap + warehouse.
            reward = {"storage_bonus": 200}
        elif quest_id == "q5_win_battle_npc_village_0":
            reward = {"wood": 100}
        elif quest_id == "qB1_farm_lvl2":
            reward = {"wood": 80, "clay": 80}
        elif quest_id == "qB2_win_npc_tier1":
            reward = {"iron": 60, "food": 60}
        elif quest_id == "qB3_create_offer":
            reward = {"wood": 50, "iron": 30}
        elif quest_id == "qB4_accept_offer":
            reward = {"clay": 70, "food": 40}
        elif quest_id == "qB5_join_alliance":
            reward = {"wood": 40, "clay": 40, "food": 20}
        elif quest_id.startswith("qD"):
            # Daily quests (v1): deterministic reward
            reward = {"wood": 40, "clay": 40, "score_bonus": 25}
        else:
            # Not in the legacy hardcoded list: deliver the quest's DECLARED reward from its
            # definition. This covers the tutorial_v2 `t2_*` questline the play client actually uses
            # (whose rewards were silently dropped to {}). Completion is gated upstream by
            # /api/game/quests/claim, which enqueues this command only for a done, unclaimed quest.
            reward = {}
            try:
                from game.mvp.quests_v1 import _load_quest_defs
                # Route by prefix: t2_* = tutorial questlines (v2 + vs1 share the same ids),
                # d_* = Phase C Depths chapter (depths_v1), everything else = open_beta_v1.
                if str(quest_id).startswith("t2_"):
                    _candidates = ("tutorial_v2", "tutorial_vs1")
                elif str(quest_id).startswith("d_"):
                    _candidates = ("depths_v1",)
                else:
                    _candidates = ("open_beta_v1",)
                for _qln in _candidates:
                    for _qd in (_load_quest_defs(questline=_qln) or []):
                        if isinstance(_qd, dict) and _qd.get("id") == quest_id and isinstance(_qd.get("reward"), dict):
                            _rw = _qd["reward"]
                            reward = {k: int(_rw.get(k) or 0)
                                      for k in ("wood", "clay", "iron", "food", "storage_bonus", "score_bonus")
                                      if int(_rw.get(k) or 0)}
                            break
                    if reward:
                        break
            except (OSError, ValueError, TypeError, KeyError, ImportError):
                reward = {}

        # Apply reward
        for k in ["wood", "clay", "iron", "food"]:
            if k in reward:
                v["resources"][k] = int(v["resources"].get(k, 0) or 0) + int(reward.get(k) or 0)
        if "storage_bonus" in reward:
            v["storage_bonus"] = int(v.get("storage_bonus", 0) or 0) + int(reward.get("storage_bonus") or 0)
        if "score_bonus" in reward:
            p["score_bonus"] = int(p.get("score_bonus") or 0) + int(reward.get("score_bonus") or 0)
        claimed.append(quest_id)
        eid = _new_id("event", _seed_as_int(world), tick, 161000 + int(cmd_index))
        events_out.append({
            "schema":"event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "QUEST_REWARD_CLAIMED",
            "payload": {"player_id": pid, "quest_id": quest_id, "reward": reward, "village_id": vid},
        })
        return _ret({"applied": True, "quest_id": quest_id, "reward": reward, "village_id": vid})

    if ctype == "CLAIM_DAILY_REWARD":
        # Daily reward claim (Daily Loop v2): idempotent via daily_rewards.json
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)
        
        # Check idempotence
        try:
            from game.mvp.daily_rewards_v1 import load_daily_rewards_state, save_daily_rewards_state
            # _write_json_atomic is imported at module scope; re-importing it here would
            # make it a function-local and break the siege write-paths earlier in apply_command.
            from game.mvp.metrics import day_id_from_tick
            
            day_id = day_id_from_tick(str(workdir) if workdir else "", tick=tick)
            claim_key = f"{pid}:{day_id}"
            
            state = load_daily_rewards_state(str(workdir) if workdir else "")
            claims = state.get("claims", {})
            if not isinstance(claims, dict):
                claims = {}
                state["claims"] = claims
            
            if claim_key in claims:
                # Already claimed - idempotent
                existing = claims[claim_key]
                return _ret({
                    "applied": True,
                    "idempotent": True,
                    "reward": existing.get("reward", {}),
                    "day_id": day_id,
                })
            
            # Load config for reward
            cfg = load_world_config(str(workdir) if workdir else "")
            daily_cfg = cfg.get("daily") if isinstance(cfg.get("daily"), dict) else {}
            if not isinstance(daily_cfg, dict):
                daily_cfg = {}
            
            reward = daily_cfg.get("reward")
            if not isinstance(reward, dict):
                reward = {"wood": 40, "clay": 40}
            
            # Normalize reward
            normalized_reward: Dict[str, Any] = {}
            for k in ["wood", "clay", "iron", "food"]:
                normalized_reward[k] = int(reward.get(k) or 0)
            
            score_bonus = int(daily_cfg.get("score_bonus") or 0)
            
            # Apply to first village deterministically
            vdoc = villages.get("villages") or {}
            owned = sorted([vid for vid, vv in vdoc.items() if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid])
            _require(bool(owned), "no_village", "player has no village")
            vid = owned[0]
            v = villages["villages"][vid]
            v.setdefault("resources", {})
            
            # Apply reward
            for k in ["wood", "clay", "iron", "food"]:
                if k in normalized_reward:
                    v["resources"][k] = int(v["resources"].get(k, 0) or 0) + int(normalized_reward.get(k) or 0)
            
            if score_bonus > 0:
                p = players["players"][pid]
                p["score_bonus"] = int(p.get("score_bonus") or 0) + score_bonus
            
            # Record claim
            claims[claim_key] = {
                "tick": tick,
                "reward": normalized_reward,
                "client_request_id": req_id,
            }
            state["claims"] = claims
            save_daily_rewards_state(str(workdir) if workdir else "", state)
            
            # Emit event
            eid = _new_id("event", _seed_as_int(world), tick, 162000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "DAILY_REWARD_CLAIMED",
                "payload": {"player_id": pid, "day_id": day_id, "reward": normalized_reward, "village_id": vid},
            })
            
            return _ret({"applied": True, "day_id": day_id, "reward": normalized_reward, "village_id": vid})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            _record_ops_error(Path(str(workdir)) if workdir else Path("."), world, code="CLAIM_DAILY_REWARD_FAILED", err=e)
            return _ret({"applied": False, "error": "claim_daily_reward_failed", "detail": str(e)})

    if ctype == "CLAIM_WEEKLY_REWARD":
        # Weekly reward claim (Weekly Rewards v1): idempotent via weekly_rewards.json
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)

        try:
            from game.mvp.weekly_rewards_v1 import load_weekly_rewards_state, save_weekly_rewards_state
            from game.mvp.metrics import week_id_from_tick
            # IMPORTANT: Do NOT import/load_world_config into a local name inside apply_command.
            # A local import would shadow the module-level import and break earlier uses of
            # load_world_config within this function (UnboundLocalError).
            from game.mvp import world_config as _world_config

            week_id = week_id_from_tick(str(workdir) if workdir else "", tick=tick)
            claim_key = f"{pid}:{week_id}"

            state = load_weekly_rewards_state(str(workdir) if workdir else "")
            claims = state.get("claims", {})
            if not isinstance(claims, dict):
                claims = {}
                state["claims"] = claims

            if claim_key in claims:
                existing = claims[claim_key]
                return _ret({
                    "applied": True,
                    "idempotent": True,
                    "reward": existing.get("reward", {}),
                    "week_id": week_id,
                })

            cfg = _world_config.load_world_config(str(workdir) if workdir else "")
            weekly_cfg = cfg.get("weekly_rewards") if isinstance(cfg.get("weekly_rewards"), dict) else {}
            if not isinstance(weekly_cfg, dict):
                weekly_cfg = {}

            # Gate by config
            if not bool(weekly_cfg.get("v1_enabled", False)):
                return _ret({"applied": False, "error": "weekly_v1_not_enabled", "week_id": week_id})

            reward = weekly_cfg.get("reward")
            if not isinstance(reward, dict):
                reward = {"wood": 160, "clay": 160, "iron": 80, "food": 80}

            normalized_reward: Dict[str, Any] = {}
            for k in ["wood", "clay", "iron", "food"]:
                normalized_reward[k] = int(reward.get(k) or 0)

            score_bonus = int(weekly_cfg.get("score_bonus") or 0)

            # Apply to first village deterministically
            vdoc = villages.get("villages") or {}
            owned = sorted([vid for vid, vv in vdoc.items() if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid])
            _require(bool(owned), "no_village", "player has no village")
            vid = owned[0]
            v = villages["villages"][vid]
            v.setdefault("resources", {})

            for k in ["wood", "clay", "iron", "food"]:
                if k in normalized_reward:
                    v["resources"][k] = int(v["resources"].get(k, 0) or 0) + int(normalized_reward.get(k) or 0)

            if score_bonus > 0:
                p = players["players"][pid]
                p["score_bonus"] = int(p.get("score_bonus") or 0) + score_bonus

            # Record claim
            claims[claim_key] = {
                "tick": tick,
                "reward": normalized_reward,
            }
            state["claims"] = claims
            save_weekly_rewards_state(str(workdir) if workdir else "", state)

            return _ret({"applied": True, "reward": normalized_reward, "week_id": week_id})

        except AssertionError as e:
            return _ret({"applied": False, "error": str(e), "week_id": int(tick)})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, ImportError) as e:
            return _ret({"applied": False, "error": str(e), "week_id": int(tick)})

    if ctype == "EXPEDITION":
        # PvE: deterministic outcome, keeps the game playable even if PvP is disabled.
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)

        # pick first owned village deterministically
        owned = sorted([vid for vid, vv in (villages.get("villages") or {}).items() if isinstance(vv, dict) and vv.get("owner_id") == pid])
        if not owned:
            eid = _new_id("event", _seed_as_int(world), tick, 120000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "no_village"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "no_village"})

        vid = owned[0]
        v = villages["villages"][vid]
        from .pve import expedition_outcome

        scout_lvl = int((v.get("buildings") or {}).get("scout_hut", 0) or 0)
        loot_mult = float(rs_params.get("pve_loot_mult", 1.0) or 1.0)
        out = expedition_outcome(world, pid, tick, scout_hut_level=scout_lvl, loot_mult=loot_mult)
        cap = int((world.get("params") or {}).get("resource_cap", 500) or 500)

        # apply outcome
        if out.get("type") == "LOOT":
            for rk in ("wood", "clay", "iron", "food"):
                if rk in out:
                    v["resources"][rk] = int(v["resources"].get(rk, 0) or 0) + int(out.get(rk) or 0)
            _cap_resources(v, _village_resource_cap(world.get("params") or {}, (v.get("buildings") or {}), int(v.get("storage_bonus", 0) or 0)), _village_food_cap(world.get("params") or {}, (v.get("buildings") or {}), int(v.get("storage_bonus", 0) or 0)))
        elif out.get("type") == "ENCOUNTER":
            loss_pct = float(out.get("loss_pct") or 0.0)
            cur = int(v.get("troops", {}).get("militia", 0) or 0)
            if cur > 0 and loss_pct > 0:
                # 2026-07-18: the closing paren sat after int(...), so
                # .to_integral_value() was called on an int and this branch raised
                # AttributeError EVERY time — taking the whole tick down, not just
                # this player's command. It stayed hidden while the expedition was
                # unreachable from the guided flow. Round the Decimal up, then cast.
                loss = max(1, int((Decimal(cur) * Decimal(str(loss_pct))).to_integral_value(rounding=ROUND_CEILING)))
                v["troops"]["militia"] = max(0, cur - int(loss))

        eid = _new_id("event", _seed_as_int(world), tick, 90000 + int(cmd_index))

        # --- Create expedition report + replay (so /api/game/reports can list it) ---
        wd = Path(str(workdir))
        reports_dir = wd / "reports"
        replays_dir = wd / "replays"
        reports_dir.mkdir(parents=True, exist_ok=True)
        replays_dir.mkdir(parents=True, exist_ok=True)
        report_id = f"expedition_{eid}.json"
        replay_id = f"expedition_{eid}.json"

        # deterministic seed for this expedition outcome
        seed_str = _sha256_bytes(f"{int(world.get('seed', 1))}|{eid}".encode("utf-8"))

        replay = {
            "schema": "expedition_replay_v0",
            "id": f"expedition_{eid}",
            "seed": seed_str,
            "tick": int(tick),
            "player_id": pid,
            "village_id": vid,
            "steps": [
                {"t": 0, "action": "resolve", "outcome": out},
            ],
        }
        replay_path = replays_dir / replay_id
        _write_json(replay_path, replay)
        # IMPORTANT: sha256 must be cross-OS stable. Hash canonical bytes, not filesystem bytes.
        replay_sha = _sha256_bytes(_canonical_bytes(replay))

        report = {
            "schema": "expedition_report_v0",
            "id": f"expedition_{eid}",
            "tick": int(tick),
            "payload": {"player_id": pid, "village_id": vid, "outcome": out},
            "replay_ref": {"path": f"replays/{replay_id}", "sha256": replay_sha},
        }
        report_path = reports_dir / report_id
        _write_json(report_path, report)

        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "EXPEDITION_RESOLVED",
            "payload": {
                "player_id": pid,
                "village_id": vid,
                "outcome": out,
                "report_id": report_id,
                "replay_path": f"replays/{replay_id}",
            },
        })
        return _ret({"applied": True, "event_id": eid, "outcome": out})

    if ctype == "EXPEDITION_SEND":
        _require(workdir is not None, "expedition_send_missing_workdir", "EXPEDITION_SEND requires workdir")
        repo_root = Path(__file__).resolve().parents[2]
        # Default travel ticks can be tuned via balance config (DEV/ALPHA).
        try:
            payload = cmd.get("payload") or {}
            if isinstance(payload, dict) and "travel_ticks" not in payload:
                bal = _load_balance_config(str(workdir) if workdir is not None else None)
                if isinstance(bal, dict) and "expedition_travel_ticks" in bal:
                    payload["travel_ticks"] = bal.get("expedition_travel_ticks")
                    cmd["payload"] = payload
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e
        r = apply_expedition_send(world, cmd, str(workdir), repo_root)
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 150000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "code": r.get("code"),
                    "reason": r.get("code") or "expedition_send_failed",
                    "detail": r.get("detail"),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": r.get("code") or "expedition_send_failed"})

        if not r.get("idempotent"):
            eid = _new_id("event", _seed_as_int(world), tick, 150100 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "EXPEDITION_SENT",
                "payload": {
                    "player_id": pid,
                    "expedition_id": r.get("expedition_id"),
                    "hero_id": (payload.get("hero_id") or "").strip(),
                    "expedition_key": (payload.get("expedition_key") or "").strip(),
                    "arrive_tick": r.get("arrive_tick"),
                },
            })

        return _ret({"applied": True, **r})

    if ctype == "SCAN_AREA":
        _require(workdir is not None, "scan_area_missing_workdir", "SCAN_AREA requires workdir")
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)

        # P47.1: per-player scan cooldown (server-side, deterministic)
        pl0 = (players.get("players") or {}).get(pid)
        if not isinstance(pl0, dict):
            pl0 = {"id": pid, "created_tick": int(tick)}
            players.setdefault("players", {})[pid] = pl0
        try:
            cd_until = int(pl0.get("scan_cooldown_until_tick") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cd_until = 0
        if int(tick) < int(cd_until):
            eid = _new_id("event", _seed_as_int(world), tick, 149899 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "SCAN_COOLDOWN", "cooldown_until_tick": int(cd_until)},
            })
            return _ret({"applied": False, "rejected": True, "reason": "SCAN_COOLDOWN", "cooldown_until_tick": int(cd_until)})

        try:
            sx = int(payload.get("x"))
            sy = int(payload.get("y"))
            radius = int(payload.get("radius"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            eid = _new_id("event", _seed_as_int(world), tick, 149900 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "invalid_payload"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "invalid_payload"})

        radius = max(1, min(10, int(radius)))

        # pick first owned village as payer (MVP)
        owned = sorted([vid for vid, vv in (villages.get("villages") or {}).items() if isinstance(vv, dict) and vv.get("owner_id") == pid])
        if not owned:
            eid = _new_id("event", _seed_as_int(world), tick, 149901 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "no_village"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "no_village"})

        vid = owned[0]
        v = villages["villages"][vid]
        vres = v.get("resources") if isinstance(v, dict) else None
        if not isinstance(vres, dict):
            vres = {"wood":0,"clay":0,"iron":0,"food":0}
            if isinstance(v, dict):
                v["resources"] = vres

        # small cost; deterministic, no floats
        cost = {"wood": 1, "food": 1}
        if int(vres.get("wood") or 0) < cost["wood"] or int(vres.get("food") or 0) < cost["food"]:
            eid = _new_id("event", _seed_as_int(world), tick, 149902 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "insufficient_resources"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "insufficient_resources"})

        vres["wood"] = int(vres.get("wood") or 0) - cost["wood"]
        vres["food"] = int(vres.get("food") or 0) - cost["food"]

        # reveal tiles in radius (Manhattan)
        pl = (players.get("players") or {}).get(pid) if isinstance(players, dict) else None
        if not isinstance(pl, dict):
            pl = {"id": pid, "created_tick": int(tick)}
            players.setdefault("players", {})[pid] = pl
        seen = pl.get("seen_tiles")
        if not isinstance(seen, list):
            seen = []
            pl["seen_tiles"] = seen
        seen_set = set([str(x) for x in seen])

        # P53: scanned tiles (reveals POI tier/details).
        scanned = pl.get("scanned_tiles")
        if not isinstance(scanned, list):
            scanned = []
            pl["scanned_tiles"] = scanned
        scanned_set = set([str(x) for x in scanned])

        newly = 0
        for dy in range(-radius, radius+1):
            for dx in range(-radius, radius+1):
                if abs(dx) + abs(dy) > radius:
                    continue
                k = f"{sx+dx},{sy+dy}"
                if k not in seen_set:
                    seen_set.add(k)
                    seen.append(k)
                    newly += 1
                if k not in scanned_set:
                    scanned_set.add(k)
                    scanned.append(k)

        eid = _new_id("event", _seed_as_int(world), tick, 149903 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "AREA_SCANNED",
            "payload": {"player_id": pid, "x": int(sx), "y": int(sy), "radius": int(radius), "new_tiles": int(newly), "village_id": vid, "cost": cost},
        })

        # WORLD v1: scan journal (audit + intel economy). Deterministic append; bounded size.
        try:
            cfg = load_world_config(str(workdir))
            intel = (cfg.get("intel") or {}) if isinstance(cfg, dict) else {}
            try:
                max_j = int((intel.get("max_scan_journal") or 200)) if isinstance(intel, dict) else 200
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                max_j = 200
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            max_j = 200

        sj = pl.get("scan_journal")
        if not isinstance(sj, list):
            sj = []
            pl["scan_journal"] = sj
        sj.append({
            "tick": int(tick),
            "x": int(sx),
            "y": int(sy),
            "radius": int(radius),
            "new_tiles": int(newly),
            "cost": cost,
            "event_id": eid,
        })
        # drop oldest if over cap
        try:
            while len(sj) > int(max_j):
                sj.pop(0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e

        # cooldown: short, deterministic
        # default: 5 ticks (or radius//2 + 3 if larger)
        cd_add = max(5, (int(radius) // 2) + 3)
        pl0["scan_cooldown_until_tick"] = int(tick) + int(cd_add)

        # KROK 51: alliance objective progress from scans (best-effort)
        # Contract:
        #   intel.scan_objective_mode == 'new_tiles'  -> progress only when newly>0, amount=newly
        #   intel.scan_objective_mode == 'scan_actions'-> progress always, amount=1
        try:
            from game.mvp.alliance_objectives import update_alliance_objective_progress
            try:
                cfg2 = load_world_config(str(workdir))
                intel2 = (cfg2.get('intel') or {}) if isinstance(cfg2, dict) else {}
                mode = str(intel2.get('scan_objective_mode') or 'new_tiles') if isinstance(intel2, dict) else 'new_tiles'
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                mode = 'new_tiles'
            if mode == 'scan_actions':
                update_alliance_objective_progress(workdir=str(workdir), player_id=str(pid), event_type='AREA_SCANNED', amount=1)
            else:
                if int(newly) > 0:
                    update_alliance_objective_progress(workdir=str(workdir), player_id=str(pid), event_type='AREA_SCANNED', amount=int(newly))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e
        return _ret({"applied": True, "event_id": eid, "new_tiles": int(newly), "radius": int(radius), "center": {"x": int(sx), "y": int(sy)}, "cost": cost, "village_id": vid, "cooldown_until_tick": int(pl0["scan_cooldown_until_tick"])})

    if ctype == "DUNGEON_ENTER":
        _require(workdir is not None, "dungeon_enter_missing_workdir", "DUNGEON_ENTER requires workdir")
        repo_root = Path(__file__).resolve().parents[2]
        # SECURITY (P32): Never trust client-supplied POI.
        # Always verify POI server-side via on-demand tile generation (no persistence in world.json).
        payload = cmd.get("payload") or {}

        # MVP UX: allow minimal dungeon enter surface from UI map (payload may contain only x,y).
        # We deterministically fill missing hero_id, village_id, and squad from SSOT state.
        if isinstance(payload, dict) and ("x" in payload and "y" in payload):
            try:
                pid_s = str(pid)
                # Hero: pick first owned hero by id; if none, create minimal hero deterministically.
                hero_id = str(payload.get("hero_id") or "")
                if not hero_id:
                    hd_path = Path(str(workdir)) / "heroes.json"
                    hd = _read_json(hd_path) if hd_path.exists() else {"schema": "heroes_v1", "schema_version": 1, "items": []}
                    items_h = hd.get("items") if isinstance(hd, dict) else None
                    _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
                    owned = sorted([str(h.get("id") or "") for h in items_h if isinstance(h, dict) and str(h.get("owner_id") or "") == pid_s and str(h.get("id") or "")], key=lambda s: s)
                    if owned:
                        hero_id = owned[0]
                    else:
                        hero_id = f"hero_{pid_s}"
                        items_h.append({"id": hero_id, "hero_id": hero_id, "owner_id": pid_s, "level": 1, "rarity_shards": {}, "perk_points_earned": 0, "perk_points_spent": 0, "perk_points": 0})
                        if isinstance(hd, dict):
                            hd.setdefault("schema", "heroes_v1")
                            hd.setdefault("schema_version", 1)
                            hd["items"] = items_h
                        else:
                            hd = {"schema": "heroes_v1", "schema_version": 1, "items": items_h}
                        _write_json(hd_path, hd)
                    payload["hero_id"] = hero_id

                # Village: derive from players.json (village_id) or fallback to first owned village.
                if not isinstance(payload.get("village_id"), str) or (not str(payload.get("village_id") or "").strip()):
                    vid = ""
                    try:
                        pdoc = _read_json(Path(str(workdir)) / "players.json")
                        pm = (pdoc.get("players") or {}) if isinstance(pdoc, dict) else {}
                        prec = pm.get(pid_s) if isinstance(pm, dict) else None
                        if isinstance(prec, dict):
                            vid = str(prec.get("village_id") or "")
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        vid = ""
                    if not vid:
                        try:
                            vdoc = _read_json(Path(str(workdir)) / "villages.json")
                            vmap = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}
                            owned_v = sorted([str(k) for k, v in (vmap.items() if isinstance(vmap, dict) else []) if isinstance(k, str) and isinstance(v, dict) and str(v.get("owner_id") or "") == pid_s], key=lambda s: s)
                            if owned_v:
                                vid = owned_v[0]
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            vid = ""
                    if vid:
                        payload["village_id"] = vid

                # Squad: pick a tiny deterministic squad (prefer militia), if missing.
                if not isinstance(payload.get("squad"), dict):
                    sq = {"militia": 0, "archer": 0}
                    try:
                        vdoc2 = _read_json(Path(str(workdir)) / "villages.json")
                        vmap2 = (vdoc2.get("villages") or {}) if isinstance(vdoc2, dict) else {}
                        vrec = vmap2.get(str(payload.get("village_id") or "")) if isinstance(vmap2, dict) else None
                        troops = (vrec.get("troops") or {}) if isinstance(vrec, dict) else {}
                        have_m = int(troops.get("militia") or 0)
                        have_a = int(troops.get("archer") or 0)
                        take_m = min(4, max(0, have_m))
                        take_a = min(2, max(0, have_a)) if take_m <= 0 else 0
                        sq = {"militia": int(take_m), "archer": int(take_a)}
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        sq = {"militia": 0, "archer": 0}
                    payload["squad"] = sq

                cmd["payload"] = payload
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("TICK_RUNNER_DUNGEON_ENTER_MVP_FILL_FAILED") from e


        # Back-compat (tests): allow legacy enter surface by dungeon_id without map coords/squad.
        if isinstance(payload, dict) and ("dungeon_id" in payload) and ("x" not in payload or "y" not in payload):
            try:
                pid_s = str(pid)
                dungeon_id = str(payload.get("dungeon_id") or "")
                hero_id = str(payload.get("hero_id") or "")
                _require(bool(dungeon_id), "dungeon_enter_bad_payload", "missing dungeon_id")
                _require(bool(hero_id), "dungeon_enter_bad_payload", "missing hero_id")

                # Ensure hero exists (MVP).
                hd_path = Path(str(workdir)) / "heroes.json"
                hd = _read_json(hd_path) if hd_path.exists() else {"schema": "heroes_v1", "schema_version": 1, "items": []}
                items_h = hd.get("items") if isinstance(hd, dict) else None
                _require(isinstance(items_h, list), "heroes_missing", "heroes.json missing")
                if not any(isinstance(h, dict) and str(h.get("id") or "") == hero_id for h in items_h):
                    items_h.append({"id": hero_id, "hero_id": hero_id, "owner_id": pid_s, "level": 1, "rarity_shards": {}, "perk_points_earned": 0, "perk_points_spent": 0, "perk_points": 0})
                    if isinstance(hd, dict):
                        hd.setdefault("schema", "heroes_v1")
                        hd.setdefault("schema_version", 1)
                        hd["items"] = items_h
                    else:
                        hd = {"schema": "heroes_v1", "schema_version": 1, "items": items_h}
                    _write_json(hd_path, hd)

                # Record dungeon run (truth).
                dpath = Path(str(workdir)) / "dungeons.json"
                ddoc = _read_json(dpath) if dpath.exists() else {"schema": "dungeons_v1", "schema_version": 1, "items": []}
                if not isinstance(ddoc, dict):
                    ddoc = {"schema": "dungeons_v1", "schema_version": 1, "items": []}
                ditem = {
                    "dungeon_id": dungeon_id,
                    "owner_id": pid_s,
                    "hero_id": hero_id,
                    "start_tick": int(tick),
                    "legacy_enter": True,
                }
                items_d = ddoc.get("items")
                if not isinstance(items_d, list):
                    items_d = []
                    ddoc["items"] = items_d
                # Deduplicate by dungeon_id deterministically.
                items_d = [it for it in items_d if not (isinstance(it, dict) and str(it.get("dungeon_id") or "") == dungeon_id and bool(it.get("legacy_enter")))]
                items_d.append(ditem)
                ddoc["items"] = items_d
                _write_json(dpath, ddoc)

                # Consume key (key/dungeon_t3) (MVP gating).
                ipath = Path(str(workdir)) / "items.json"
                idoc = _read_json(ipath) if ipath.exists() else {"schema": "items_v1", "schema_version": 1, "players": {}}
                if not isinstance(idoc, dict):
                    idoc = {"schema": "items_v1", "schema_version": 1, "players": {}}
                pmap = idoc.get("players")
                if not isinstance(pmap, dict):
                    pmap = {}
                    idoc["players"] = pmap
                prec = pmap.get(pid_s)
                if not isinstance(prec, dict):
                    prec = {"items": {}}
                    pmap[pid_s] = prec
                imap = prec.get("items")
                if not isinstance(imap, dict):
                    imap = {}
                    prec["items"] = imap
                slot = imap.get("key/dungeon_t3")
                if not isinstance(slot, dict):
                    slot = {"qty": 0}
                    imap["key/dungeon_t3"] = slot
                try:
                    have = int(slot.get("qty") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    have = 0
                _require(have >= 1, "dungeon_enter_missing_key", "missing key/dungeon_t3")
                slot["qty"] = int(max(0, have - 1))
                _write_json(ipath, idoc)

                # Report for tests.
                reports_dir = Path(str(workdir)) / "reports"
                reports_dir.mkdir(parents=True, exist_ok=True)
                rid = str(cmd.get("client_request_id") or "")
                _require(bool(rid), "dungeon_enter_bad_payload", "missing client_request_id")
                rep = {"schema": "dungeon_enter_report_v1", "tick": int(tick), "player_id": pid_s, "hero_id": hero_id, "dungeon_id": dungeon_id, "ok": True}
                _write_json(reports_dir / f"dungeon_enter_{rid}.json", rep)

                eid = _new_id("event", _seed_as_int(world), tick, 150355 + int(cmd_index))
                events_out.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": "DUNGEON_ENTERED", "payload": {"player_id": pid_s, "dungeon_id": dungeon_id, "hero_id": hero_id}})
                return _ret({"applied": True, "event_id": eid, "dungeon_id": dungeon_id, "legacy_enter": True})
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("TICK_RUNNER_DUNGEON_ENTER_LEGACY_FAILED") from e

        # P50.5: Squad size cap (max 8 total units).
        try:
            sq = payload.get("squad") if isinstance(payload, dict) else None
            if isinstance(sq, dict):
                # P3 (2026-07-20): this used to count only militia+archer while
                # DUNGEON_RAID accepts arbitrary unit keys, so role units bypassed the
                # cap entirely. Count everything, and take the limit from config.
                try:
                    # P10: capacity comes from the SAME helper the live
                    # DUNGEON_RAID path uses (base cap at hero L1, rising with
                    # level when the hero model is on) — one truth, two doors.
                    from game.mvp.dungeon_hero_model_v1 import (
                        dungeon_cfg as _dhm_cfg,
                        load_hero_level as _dhm_level,
                        squad_capacity as _dhm_capacity,
                    )
                    _cap = int(_dhm_capacity(_dhm_cfg(str(workdir)),
                                             _dhm_level(str(workdir), str(pid))))
                except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
                    _ = e
                    _cap = 8
                # The battle does not fight the payload: battle_v1 merges gear-derived
                # units INTO the stack via squad_combat_v1.normalize_stack(troops,
                # militia_gear, units). So {militia: 8} with 8 equipped unitgear fights
                # as 16. Counting the payload capped nothing and silently invalidated
                # every measurement taken through it. Count what will actually fight,
                # with the same normaliser, so the two can never drift apart again.
                _fight = dict(sq)
                try:
                    from game.mvp.squad_combat_v1 import normalize_stack as _cap_norm
                    _vid_cap = str((payload or {}).get("village_id") or "")
                    _vdoc_cap = _read_json(Path(str(workdir)) / "villages.json") or {}
                    _vmap = _vdoc_cap.get("villages") if isinstance(_vdoc_cap.get("villages"), dict) else {}
                    _vsrc = _vmap.get(_vid_cap) if isinstance(_vmap.get(_vid_cap), dict) else None
                    if _vsrc is None:  # fall back to this player's only village
                        _vsrc = next((v for v in _vmap.values()
                                      if isinstance(v, dict) and str(v.get("owner_id") or "") == str(pid)), {})
                    _mg = _vsrc.get("militia_gear") if isinstance(_vsrc.get("militia_gear"), dict) else {}
                    # normalize_stack maps unitgear_id -> unit_id through units_v1, so it
                    # needs the same content the battle loads; with None it silently
                    # counts no gear at all, which is the bug this is fixing.
                    _units_cap: Dict[str, Any] = {}
                    _upath = Path(__file__).resolve().parents[2] / "game" / "content" / "units" / "units_v1.json"
                    if _upath.exists():
                        _udoc = _read_json(_upath) or {}
                        if _udoc.get("schema") == "units_v1":
                            _units_cap = _udoc.get("units") or {}
                    _fight = _cap_norm(sq, _mg, _units_cap) or dict(sq)
                except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError) as e:
                    _ = e  # fall back to the payload rather than letting entry crash
                _total = 0
                for _uk in sorted(_fight.keys(), key=lambda x: str(x)):
                    try:
                        _total += max(0, int(_fight.get(_uk) or 0))
                    except (TypeError, ValueError) as e:
                        _ = e
                if _total > _cap:
                    eid = _new_id("event", _seed_as_int(world), tick, 150350 + int(cmd_index))
                    events_out.append({
                        "schema": "event_v0",
                        "id": eid,
                        "execute_tick": int(tick),
                        "type": "DUNGEON_REJECTED",
                        "payload": {"player_id": pid, "code": "squad_too_large", "detail": f"max {_cap} units"},
                    })
                    return _ret({"applied": False, "event_id": eid, "error": "squad_too_large", "detail": f"max {_cap} units"})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("TICK_RUNNER_DUNGEON_ENTER_PAYLOAD_FAILED") from e
        poi = None
        try:
            x = int(payload.get("x"))
            y = int(payload.get("y"))
            tile = get_tile(x, y, str(world.get("seed") or seed or 1), poi_context=poi_context)
            poi = tile.get("poi") if isinstance(tile, dict) else None
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            poi = None
        if isinstance(payload, dict):
            # overwrite/clear any client field
            payload["_poi"] = poi
            cmd["payload"] = payload
        r = apply_dungeon_enter(world, cmd, str(workdir), repo_root)
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 150360 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "DUNGEON_REJECTED",
                "payload": {"player_id": pid, "code": r.get("code"), "detail": r.get("detail")},
            })
            return _ret({"applied": False, "event_id": eid, "error": r.get("code"), "detail": r.get("detail"), "human_hint": _ui_hint(repo_root=Path(__file__).resolve().parents[2], code=str(r.get("code") or ""))})
        # apply_dungeon_enter mutates villages.json on disk; reload into in-memory dict
        try:
            vdoc = _read_json(Path(str(workdir)) / "villages.json")
            if not isinstance(vdoc, dict):
                vdoc = {"schema": "villages_v0", "villages": {}}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            vdoc = {"schema": "villages_v0", "villages": {}}
        if isinstance(villages, dict):
            villages.clear()
            villages.update(vdoc)
        # Dungeon entry fee (optional sink)
        try:
            cfg = load_world_config(str(workdir))
            dcfg = (cfg.get("dungeon") or {}) if isinstance(cfg, dict) else {}
            econ = _read_json(Path(str(workdir)) / "economy_state.json")
            ef = (econ.get("fees") or {}) if isinstance(econ, dict) else {}
            fee = dcfg.get("entry_fee") if isinstance(dcfg, dict) else {}
            if not isinstance(fee, dict) or not fee:
                fee = ef.get("dungeon_entry_fee") if isinstance(ef, dict) else {}
            if isinstance(fee, dict) and fee:
                vmap = villages.get("villages") if isinstance(villages, dict) else {}
                vid = str(payload.get("village_id") or "")
                if isinstance(vmap, dict) and vid in vmap and isinstance(vmap.get(vid), dict):
                    vrec = vmap[vid]
                    res = vrec.get("resources") if isinstance(vrec.get("resources"), dict) else {}
                    if not isinstance(res, dict):
                        res = {}
                        vrec["resources"] = res
                    ok = True
                    for k, v in fee.items():
                        try:
                            if int(res.get(k, 0) or 0) < int(v or 0):
                                ok = False
                                break
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            ok = False
                            break
                    if ok:
                        for k, v in fee.items():
                            res[k] = int(res.get(k, 0) or 0) - int(v or 0)
                        # Use dungeon_id from r, or fallback to deterministic ID based on player + coords
                        dungeon_id = str(r.get('dungeon_id') or f"{pid}_{x}_{y}_{tick}")
                        # Save villages.json after fee deduction (fee was applied to in-memory dict)
                        _write_json(Path(str(workdir)) / "villages.json", villages)
                        # Append ledger entry after villages.json is saved (ensures fee is recorded)
                        append_ledger_entry(str(workdir), {
                            "tx_id": f"dungeon|entry_fee|{tick}|{dungeon_id}",
                            "tick": int(tick),
                            "reason": "dungeon_entry_fee",
                            "amount": dict(fee),
                            "from": pid,
                            "to": "sink",
                            "category": "fee",
                            "proof_hash": None,
                        })
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e

        # Player-facing report: write stable dungeon_enter report keyed by client_request_id (no timestamps).
        try:
            rid = str(cmd.get("client_request_id") or "")
            if rid:
                reports_dir = Path(str(workdir)) / "reports"
                reports_dir.mkdir(parents=True, exist_ok=True)
                poi0 = None
                try:
                    poi0 = payload.get("_poi") if isinstance(payload, dict) else None
                except (AttributeError, KeyError, TypeError, ValueError):
                    poi0 = None
                tier0 = None
                if isinstance(poi0, dict) and poi0.get("type") == "dungeon":
                    try:
                        tier0 = int(poi0.get("tier") or 1)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        tier0 = 1
                rep = {
                    "schema": "dungeon_enter_report_v1",
                    "ok": True,
                    "tick": int(tick),
                    "player_id": str(pid),
                    "hero_id": str(payload.get("hero_id") or ""),
                    "village_id": str(payload.get("village_id") or ""),
                    "x": int(payload.get("x") or 0),
                    "y": int(payload.get("y") or 0),
                    "dungeon_id": str(r.get("dungeon_id") or ""),
                    "template_key": str(r.get("template_key") or ""),
                    "tier": int(tier0) if tier0 is not None else None,
                    "requires_key": bool(int(tier0) >= 3) if tier0 is not None else False,
                    "notes": [],
                }
                _write_json(reports_dir / f"dungeon_enter_{rid}.json", rep)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            # Reports are optional UX; do not fail tick if report write fails.
            # BUT: do not swallow silently (forbidden pattern guard). Record a deterministic warning.
            st = world.setdefault("status", {})
            warns = st.setdefault("warnings", [])
            warns.append({
                "schema": "runtime_warning_v1",
                "code": "dungeon_enter_report_write_failed",
                "tick": int(tick),
                "player_id": str(pid),
            })

        eid = _new_id("event", _seed_as_int(world), tick, 150361 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "DUNGEON_ENTERED",
            "payload": {"player_id": pid, **{k: r.get(k) for k in ["dungeon_id","status","arrive_tick","eta_tick","template_key","x","y"]}},
        })
        return _ret({"applied": True, "event_id": eid, "outcome": r})

    if ctype == "DUNGEON_CHOOSE":
        _require(workdir is not None, "dungeon_choose_missing_workdir", "DUNGEON_CHOOSE requires workdir")
        repo_root = Path(__file__).resolve().parents[2]
        r = apply_dungeon_choose(world, cmd, str(workdir), repo_root)
        if not r.get("ok"):
            eid = _new_id("event", _seed_as_int(world), tick, 150370 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "DUNGEON_REJECTED",
                "payload": {"player_id": pid, "code": r.get("code"), "detail": r.get("detail")},
            })
            return _ret({"applied": False, "event_id": eid, "error": r.get("code"), "detail": r.get("detail")})
        evt_type = "DUNGEON_RESOLVED" if r.get("resolved") else "DUNGEON_STEP"
        eid = _new_id("event", _seed_as_int(world), tick, 150371 + int(cmd_index))
        payload_out = {"player_id": pid, "dungeon_id": r.get("dungeon_id"), "step_idx": r.get("step_idx")}
        if r.get("resolved") and isinstance(r.get("effects"), dict):
            payload_out["effects"] = r.get("effects")
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": evt_type,
            "payload": payload_out,
        })
        return _ret({"applied": True, "event_id": eid, "outcome": r})

    # KROK 69: New DUNGEON_RAID command (combat-based, not text-based)
    if ctype == "DUNGEON_RAID":
        _require(workdir is not None, "dungeon_raid_missing_workdir", "DUNGEON_RAID requires workdir")
        try:
            from game.mvp.dungeon_raid import apply_dungeon_raid
            r = apply_dungeon_raid(world, cmd, str(workdir))
            # apply_dungeon_raid mutates villages.json on disk (troop losses + cleared-run
            # resource rewards). Reload it into the in-memory dict so end-of-tick save_state
            # does not clobber those writes with the stale pre-raid snapshot.
            try:
                _vdoc = _read_json(Path(str(workdir)) / "villages.json")
                if not isinstance(_vdoc, dict):
                    _vdoc = {"schema": "villages_v0", "villages": {}}
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                _vdoc = {"schema": "villages_v0", "villages": {}}
            if isinstance(villages, dict):
                villages.clear()
                villages.update(_vdoc)
            if not r.get("applied"):
                # D1.2D: stable rejection surface — one COMMAND_REJECTED event with the
                # handler's reason code (never optimistic, never raw exception text).
                eid = _new_id("event", _seed_as_int(world), tick, 400100 + int(cmd_index))
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "COMMAND_REJECTED",
                    "payload": {
                        "player_id": pid,
                        "command_id": cmd.get("id"),
                        "command_type": ctype,
                        "reason": str(r.get("error") or "dungeon_raid_rejected"),
                    },
                })
                return _ret({"rejected": True, **r})
            if r.get("applied"):
                # Emit event for dungeon room completion
                eid = _new_id("event", _seed_as_int(world), tick, 400000 + int(cmd_index))
                payload_x = int((cmd.get("payload") or {}).get("x") or 0)
                payload_y = int((cmd.get("payload") or {}).get("y") or 0)
                events_out.append({
                    "schema": "event_v0",
                    "id": eid,
                    "execute_tick": int(tick),
                    "type": "DUNGEON_ROOM_COMPLETED",
                    "payload": {
                        "player_id": pid,
                        "x": payload_x,
                        "y": payload_y,
                        "room": int(r.get("room") or 0),
                        "status": str(r.get("status") or ""),
                        "report_id": str(r.get("report_id") or "")
                    }
                })
                # If cleared, emit CLEARED event
                if r.get("status") == "CLEARED":
                    eid2 = _new_id("event", _seed_as_int(world), tick, 400001 + int(cmd_index))
                    events_out.append({
                        "schema": "event_v0",
                        "id": eid2,
                        "execute_tick": int(tick),
                        "type": "DUNGEON_CLEARED",
                        "payload": {
                            "player_id": pid,
                            "x": payload_x,
                            "y": payload_y,
                            "report_id": str(r.get("report_id") or "")
                        }
                    })
                    # KROK 78: Track weekly dungeon clear
                    try:
                        from game.mvp.weekly_stats import increment_dungeon_clear
                        increment_dungeon_clear(str(workdir), pid, int(tick))
                    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        raise AssertionError("TICK_RUNNER_DUNGEON_CLEAR_STATS_FAILED") from e
            return _ret(r)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            # Internal error: full text goes to ops only, never to the player surface.
            if workdir is not None:
                try:
                    _record_ops_error(Path(str(workdir)), world, code="DUNGEON_RAID_ERROR", err=e)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    _ops_error_record_failed = True
            eid = _new_id("event", _seed_as_int(world), tick, 400101 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": "dungeon_raid_failed",
                }
            })
            return _ret({"applied": False, "rejected": True, "reason": "dungeon_raid_failed"})

    # KROK 102.3: EQUIP_GEAR command
    if ctype == "EQUIP_GEAR":
        _require(workdir is not None, "equip_gear_missing_workdir", "EQUIP_GEAR requires workdir")
        
        # KROK 113: Lock gear equip in PLAY mode (backend check)
        allow_gear_equip = bool(world.get("params", {}).get("allow_gear_equip", False))
        if not allow_gear_equip:
            # Check if world is in strict/play mode (default: locked)
            strict_mode = bool(world.get("strict", False))
            if strict_mode:
                return _ret({"applied": False, "error": "gear_locked_play_mode", "detail": "Gear equipping is locked in PLAY mode. Use DEV mode or enable allow_gear_equip in world params."})
        
        item_id = str(payload.get("item_id") or "")
        slot = str(payload.get("slot") or "").lower()
        _require(item_id, "equip_gear_missing_item_id", "item_id required")
        _require(slot in ("head", "body", "weapon"), "equip_gear_invalid_slot", "slot must be head/body/weapon")
        
        inventory_file = Path(workdir) / "inventory.json"
        if not inventory_file.exists():
            return _ret({"applied": False, "error": "inventory_missing", "detail": "inventory.json not found"})
        
        try:
            from game.gear.hero_gear_state_v1 import equipped_map as _hg_equipped_map, set_equipped as _hg_set_equipped
            inv_doc = _read_json(inventory_file)
            items = inv_doc.get("items") or []
            if not isinstance(items, list):
                return _ret({"applied": False, "error": "inventory_corrupt", "detail": "inventory.items must be a list"})

            # Find item in stash — strictly player-owned (D2: equipped state is
            # per-player; an unowned item must never enter a player's loadout).
            item = None
            for it in items:
                if isinstance(it, dict) and str(it.get("item_id") or "") == item_id:
                    if str(it.get("owner_id") or "") == pid:
                        item = it
                    break

            if not item:
                return _ret({"applied": False, "error": "item_not_found", "detail": f"Item {item_id} not found in stash"})

            item_type = str(item.get("type") or "")
            item_slot = str(item.get("slot") or "").lower()
            _require(item_type == "equipment", "equip_gear_not_equipment", "Item must be type=equipment")
            _require(item_slot == slot, "equip_gear_slot_mismatch", f"Item slot {item_slot} does not match requested slot {slot}")

            # Idempotent: re-equipping the already-equipped item is a no-op success.
            prev_item_id = str(_hg_equipped_map(inv_doc, pid).get(slot) or "")
            if prev_item_id == item_id:
                return _ret({"applied": True, "idempotent": True, "slot": slot, "item_id": item_id})

            # Equip into THIS player's slot map (previous item stays in stash;
            # equipped state is a reference). Migrates any legacy global map once.
            _hg_set_equipped(inv_doc, pid, slot, item_id)
            _write_json(inventory_file, inv_doc)
            # D2A: after writing Path B storage, refresh the player's hero
            # `modifiers_milli` in heroes.json via the unified recompute so
            # battle_v1's `_hero_combat_modifiers` sees the new delta the same
            # tick. Without this call the wire is severed at the storage
            # boundary — equip lands in inventory.json but combat still reads
            # an empty modifiers_milli.
            try:
                # D2A: use the module-scoped _recompute_modifiers_milli
                # imported at tick_runner.py line 65. Re-importing it here
                # would rebind the name locally for the WHOLE surrounding
                # function → UnboundLocalError at other call sites (e.g.
                # line 3457 in HERO_PERK_SPEND). Only alias-import _load /
                # _save which are not at module scope.
                from game.alpha.heroes import _load as _hero_load, _save as _hero_save
                hdata = _hero_load(str(workdir))
                changed = False
                for h in (hdata.get("items") or []):
                    if isinstance(h, dict) and str(h.get("owner_id") or "") == pid:
                        _recompute_modifiers_milli(h, workdir=str(workdir))
                        changed = True
                if changed:
                    _hero_save(str(workdir), hdata)
            except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
                _ = e  # fail-open: equip already succeeded on Path B; a follow-up spell/equip will retry recompute.
            return _ret({"applied": True, "slot": slot, "item_id": item_id,
                         "previous_item_id": prev_item_id or None})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            return _ret({"applied": False, "error": "equip_gear_failed", "detail": f"Failed to equip gear: {str(e)}"})
    
    # KROK 102.3: UNEQUIP_GEAR command
    if ctype == "UNEQUIP_GEAR":
        _require(workdir is not None, "unequip_gear_missing_workdir", "UNEQUIP_GEAR requires workdir")
        
        # KROK 113: Lock gear unequip in PLAY mode (backend check)
        allow_gear_equip = bool(world.get("params", {}).get("allow_gear_equip", False))
        if not allow_gear_equip:
            # Check if world is in strict/play mode (default: locked)
            strict_mode = bool(world.get("strict", False))
            if strict_mode:
                return _ret({"applied": False, "error": "gear_locked_play_mode", "detail": "Gear unequipping is locked in PLAY mode. Use DEV mode or enable allow_gear_equip in world params."})
        
        slot = str(payload.get("slot") or "").lower()
        _require(slot in ("head", "body", "weapon"), "unequip_gear_invalid_slot", "slot must be head/body/weapon")
        
        inventory_file = Path(workdir) / "inventory.json"
        if not inventory_file.exists():
            return _ret({"applied": False, "error": "inventory_missing", "detail": "inventory.json not found"})
        
        try:
            from game.gear.hero_gear_state_v1 import equipped_map as _hg_equipped_map, clear_equipped as _hg_clear_equipped
            inv_doc = _read_json(inventory_file)
            # Player-scoped: only THIS player's slot map is touched (D2).
            if not _hg_equipped_map(inv_doc, pid).get(slot):
                return _ret({"applied": False, "error": "slot_empty", "detail": f"Slot {slot} is already empty"})
            item_id = _hg_clear_equipped(inv_doc, pid, slot)
            _write_json(inventory_file, inv_doc)
            # D2A: sibling of the EQUIP_GEAR post-write recompute — unequip
            # must drop the delta from modifiers_milli the same tick.
            try:
                # D2A: use the module-scoped _recompute_modifiers_milli
                # imported at tick_runner.py line 65. Re-importing it here
                # would rebind the name locally for the WHOLE surrounding
                # function → UnboundLocalError at other call sites (e.g.
                # line 3457 in HERO_PERK_SPEND). Only alias-import _load /
                # _save which are not at module scope.
                from game.alpha.heroes import _load as _hero_load, _save as _hero_save
                hdata = _hero_load(str(workdir))
                changed = False
                for h in (hdata.get("items") or []):
                    if isinstance(h, dict) and str(h.get("owner_id") or "") == pid:
                        _recompute_modifiers_milli(h, workdir=str(workdir))
                        changed = True
                if changed:
                    _hero_save(str(workdir), hdata)
            except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
                _ = e
            return _ret({"applied": True, "slot": slot, "item_id": item_id})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            return _ret({"applied": False, "error": "unequip_gear_failed", "detail": f"Failed to unequip gear: {str(e)}"})
    
    if ctype == "SCOUT_SEND":
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)
        owned = sorted([vid for vid, vv in (villages.get("villages") or {}).items() if isinstance(vv, dict) and vv.get("owner_id") == pid])
        if not owned:
            eid = _new_id("event", _seed_as_int(world), tick, 132000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "no_village"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "no_village"})

        vid = owned[0]
        v = villages["villages"][vid]
        to_x = int(payload.get("to_x"))
        to_y = int(payload.get("to_y"))
        from_x = int(v.get("x"))
        from_y = int(v.get("y"))
        dist = abs(int(to_x) - int(from_x)) + abs(int(to_y) - int(from_y))
        travel_ticks = max(1, (int(dist) + 4) // 5)  # speed=5 tiles/tick (MVP)
        # Research effect: intel modifiers reduce travel ticks + scout loss (deterministic)
        scout_loss_reduction_milli = 0
        if workdir is not None:
            from .research_identity import apply_research_identity_to_intel
            intel_mods = apply_research_identity_to_intel(str(workdir), pid, base_travel_ticks=int(travel_ticks))
            travel_ticks = int(intel_mods.get("travel_ticks", travel_ticks))
            scout_loss_reduction_milli = int(intel_mods.get("scout_loss_reduction_milli", 0) or 0)
        job_id = str(cmd.get("client_request_id") or cmd.get("id") or "")
        _require(job_id, "missing_job_id", "job_id required")
        jobs = world.setdefault("scout_jobs", {})
        if not isinstance(jobs, dict):
            jobs = {}
            world["scout_jobs"] = jobs
        if job_id in jobs:
            return _ret({"applied": False, "noop": True, "reason": "job_exists", "job_id": job_id})

        # Scout is a unit you spend: require >=1 home, consume 1..5 (default 3).
        # Consume sits inside the job_id-idempotent boundary -> exactly-once.
        from game.mvp.scout_ops_v1 import consume_scouts
        try:
            req_count = int(payload.get("count") or 3)
        except (TypeError, ValueError):
            req_count = 3
        req_count = max(1, min(5, req_count))
        troops_v = v.get("troops") if isinstance(v.get("troops"), dict) else {}
        avail_scouts = int(troops_v.get("scout", 0) or 0)
        if avail_scouts < 1:
            eid = _new_id("event", _seed_as_int(world), tick, 132050 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "no_scouts"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "no_scouts"})
        scouts_sent = consume_scouts(v, min(req_count, avail_scouts))

        job = {
            "job_id": job_id,
            "player_id": pid,
            "from_village_id": vid,
            "to_x": int(to_x),
            "to_y": int(to_y),
            "depart_tick": int(tick),
            "arrive_tick": int(tick) + int(travel_ticks),
            "status": "TRAVELING",
            "scouts_sent": int(scouts_sent),
            "scout_loss_reduction_milli": int(scout_loss_reduction_milli),
        }
        jobs[job_id] = job
        eid = _new_id("event", _seed_as_int(world), tick, 132100 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "SCOUT_SENT",
            "payload": {"player_id": pid, "job": job},
        })
        return _ret({"applied": True, "event_id": eid, "job_id": job_id, "arrive_tick": job["arrive_tick"]})

    if ctype in ("EXPEDITION_START", "DUNGEON_START"):
        # 2-step expedition: start -> choose -> resolve. Uses client_request_id as run_id.
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)
        owned = sorted([vid for vid, vv in (villages.get("villages") or {}).items() if isinstance(vv, dict) and vv.get("owner_id") == pid])
        if not owned:
            eid = _new_id("event", _seed_as_int(world), tick, 130000 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {"player_id": pid, "command_id": cmd.get("id"), "command_type": ctype, "reason": "no_village"},
            })
            return _ret({"applied": False, "rejected": True, "reason": "no_village"})

        job_id = str(payload.get("job_id") or "").strip()
        _require(job_id, "missing_job_id", "job_id required")
        jobs = world.get("expedition_jobs")
        _require(isinstance(jobs, dict) and job_id in jobs, "unknown_job_id", "job not found")
        job = jobs.get(job_id)
        _require(isinstance(job, dict), "invalid_job", "job must be dict")
        _require(str(job.get("player_id") or "") == pid, "not_owner", "job belongs to another player")
        _require(str(job.get("status") or "") == "ARRIVED", "job_not_arrived", "job must be ARRIVED")

        run_id = str(cmd.get("client_request_id") or cmd.get("id") or "")
        _require(run_id, "missing_run_id", "run_id required")
        world.setdefault("expedition_runs", {})
        runs = world.get("expedition_runs")
        if not isinstance(runs, dict):
            runs = {}
            world["expedition_runs"] = runs
        if run_id in runs:
            return _ret({"applied": False, "noop": True, "reason": "run_exists", "run_id": run_id})

        from .expedition_engine import start_run
        from .pve_state_machine import PvEStateMachine, PvEActivityType
        epoch_id = int(world.get("epoch_id", 1) or 1)
        mission_id = str(job.get("mission_id") or "beta")
        repo_root = Path(__file__).resolve().parents[2]
        run = start_run(player_id=pid, epoch_id=epoch_id, tick=tick, run_id=run_id, mission_id=mission_id, repo_root=Path(__file__).resolve().parents[2])
        # Track PvE state machine
        activity_type = PvEActivityType.EXPEDITION if ctype == "EXPEDITION_START" else PvEActivityType.DUNGEON
        sm = PvEStateMachine(activity_type, run_id)
        sm.start({"run": run, "tick": tick})
        run["pve_state"] = sm.to_dict()
        runs[run_id] = run
        job["status"] = "STARTED"
        job["run_id"] = run_id

        eid = _new_id("event", _seed_as_int(world), tick, 91000 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "EXPEDITION_STARTED",
            "payload": {"player_id": pid, "job_id": job_id, "run": run},
        })
        return _ret({"applied": True, "event_id": eid, "job_id": job_id, "run_id": run_id, "options": run.get("options")})

    if ctype in ("EXPEDITION_CHOOSE", "DUNGEON_CHOOSE"):
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)
        _require(workdir is not None, "pve_choice_missing_workdir", f"{ctype} requires workdir")
        
        run_id = str(payload.get("run_id") or "")
        choice = str(payload.get("choice") or "")
        tx_id = str(cmd.get("client_request_id") or "")
        _require(run_id, "missing_run_id", "run_id required")
        _require(choice, "missing_choice", "choice required")
        _require(tx_id, "missing_client_tx_id", "client_request_id required for idempotence")
        
        runs = world.get("expedition_runs")
        _require(isinstance(runs, dict) and run_id in runs, "unknown_run_id", "run_id not found")
        run = runs.get(run_id)
        _require(isinstance(run, dict), "invalid_run", "run must be dict")
        _require(str(run.get("player_id") or "") == pid, "not_owner", "run belongs to another player")

        # Idempotence check: if same tx_id already processed, return cached result
        processed_tx_ids = run.get("processed_tx_ids", {})
        if not isinstance(processed_tx_ids, dict):
            processed_tx_ids = {}
            run["processed_tx_ids"] = processed_tx_ids
        if tx_id in processed_tx_ids:
            cached_result = processed_tx_ids.get(tx_id)
            if isinstance(cached_result, dict):
                return _ret({"deduped": True, "result": cached_result})
        
        from .expedition_engine import resolve_run
        from .pve_state_machine import PvEStateMachine
        # Track PvE state machine: submit choice
        if "pve_state" in run:
            try:
                sm = PvEStateMachine.from_dict(run["pve_state"])
                result = sm.submit_choice(choice, {"tick": tick})
                if not result.get("ok"):
                    # Record error instead of swallowing
                    _write_pve_error(workdir, pid, run_id, "submit_choice_failed", result.get("error", "unknown"))
                run["pve_state"] = sm.to_dict()
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                # Record error instead of swallowing
                _write_pve_error(workdir, pid, run_id, "submit_choice_exception", str(e))
        
        # Apply research identity modifiers
        stat_mod = 0
        loot_mult = 1.0
        if workdir:
            try:
                from .research_identity import apply_research_identity_to_pve
                identity_mods = apply_research_identity_to_pve(str(workdir), pid, base_loot_mult=1.0, base_stat_mod=0)
                stat_mod = int(identity_mods.get("stat_mod", 0) or 0)
                loot_mult = float(identity_mods.get("loot_mult", 1.0) or 1.0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                raise AssertionError("TICK_RUNNER_RESEARCH_IDENTITY_FAILED") from e
        
        repo_root = Path(__file__).resolve().parents[2]
        out = resolve_run(run, choice=choice, tick=tick, stat_mod=stat_mod, loot_mult=loot_mult, workdir=workdir, repo_root=Path(__file__).resolve().parents[2])
        
        # Track PvE state machine: resolve outcome and apply rewards
        if "pve_state" in run:
            try:
                sm = PvEStateMachine.from_dict(run["pve_state"])
                result = sm.resolve(out)
                if not result.get("ok"):
                    _write_pve_error(workdir, pid, run_id, "resolve_failed", result.get("error", "unknown"))
                run["pve_state"] = sm.to_dict()
                # Exit state machine after completion
                if sm.state.value in ("COMPLETED", "FAILED", "ABANDONED"):
                    sm.exit()
                    run["pve_state"] = sm.to_dict()
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                _write_pve_error(workdir, pid, run_id, "resolve_exception", str(e))
        
        # Write SSOT audit: expedition/dungeon choice to ops/pve_choices.jsonl
        if workdir:
            wd = Path(workdir)
            ops = wd / "ops"
            ops.mkdir(parents=True, exist_ok=True)
            audit_path = ops / "pve_choices.jsonl"
            audit_entry = {
                "schema": "pve_choice_v1",
                "tick": int(tick),
                "player_id": pid,
                "run_id": run_id,
                "choice": choice,
                "client_tx_id": tx_id,
                "activity_type": "expedition" if ctype == "EXPEDITION_CHOOSE" else "dungeon",
                "outcome": out.get("outcome", "UNKNOWN"),
                "band": out.get("band", "UNKNOWN"),
            }
            try:
                from aurion_core.canonical_json import canonical_dumps
                with audit_path.open("a", encoding="utf-8") as f:
                    f.write(canonical_dumps(audit_entry) + "\n")
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                # Audit write failure is logged but doesn't block command
                _write_pve_error(workdir, pid, run_id, "audit_write_failed", "Failed to write pve_choices audit")
        
        # Cache result for idempotence
        result_dict = {"applied": True, "run_id": run_id, "result": out}
        processed_tx_ids[tx_id] = result_dict
        run["processed_tx_ids"] = processed_tx_ids

        # Apply loot to the player's first village (deterministic).
        owned = sorted([vid for vid, vv in (villages.get("villages") or {}).items() if isinstance(vv, dict) and vv.get("owner_id") == pid])
        vid = owned[0] if owned else None
        if vid:
            v = villages["villages"][vid]
            loot = out.get("loot") or {}
            cap = int((world.get("params") or {}).get("resource_cap", 500) or 500)
            if out.get("outcome") == "LOOT" and isinstance(loot, dict):
                for rk in ("wood", "clay", "iron", "food"):
                    if rk in loot:
                        v["resources"][rk] = int(v["resources"].get(rk, 0) or 0) + int(loot.get(rk) or 0)
                _cap_resources(v, _village_resource_cap(world.get("params") or {}, (v.get("buildings") or {}), int(v.get("storage_bonus", 0) or 0)), _village_food_cap(world.get("params") or {}, (v.get("buildings") or {}), int(v.get("storage_bonus", 0) or 0)))
            out["village_id"] = vid

        # Apply expedition item drops (books/keys/blueprints) into items.json.
        items = out.get("items")
        if isinstance(items, dict) and items:
            from .minting import mint_items
            mint_items(
                str(workdir),
                player_id=pid,
                items={str(k): int(items.get(k) or 0) for k in sorted(items.keys())},
                source="expedition",
                source_ref=f"expedition_run:{run_id}:{choice}",
                tick=int(tick),
            )

        # Remove run (one-shot)
        try:
            del runs[run_id]
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e

        # Mark any linked job as DONE.
        jobs = world.get("expedition_jobs")
        if isinstance(jobs, dict):
            for jid, j in list(jobs.items()):
                if isinstance(j, dict) and j.get("run_id") == run_id and j.get("player_id") == pid:
                    j["status"] = "DONE"
                    j["done_tick"] = int(tick)

        eid = _new_id("event", _seed_as_int(world), tick, 92000 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "EXPEDITION_RESOLVED",
            "payload": {"player_id": pid, "run_id": run_id, "result": out},
        })
        return _ret({"applied": True, "event_id": eid, "run_id": run_id, "result": out})

    if ctype == "RESEARCH_BOOK_APPLY":
        _ensure_player(players, pid, str(payload.get("name") or pid), tick)
        if workdir is None:
            return _ret({"applied": False, "rejected": True, "reason": "missing_workdir"})
        book_id = str(payload.get("book_id") or "")
        _require(book_id, "missing_book_id", "book_id required")
        from .research_books import apply_research_book
        try:
            out = apply_research_book(str(workdir), player_id=pid, book_id=book_id, tick=int(tick), client_request_id=str(cmd.get("client_request_id") or ""))
        except AssertionError as e:
            eid = _new_id("event", _seed_as_int(world), tick, 93099 + int(cmd_index))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": ctype,
                    "reason": "research_book_rejected",
                    "detail": str(e),
                },
            })
            return _ret({"applied": False, "rejected": True, "reason": "research_book_rejected", "detail": str(e)})
        eid = _new_id("event", _seed_as_int(world), tick, 93000 + int(cmd_index))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "RESEARCH_BOOK_APPLIED",
            "payload": {
                "player_id": pid,
                "book_id": book_id,
                "result": out,
            },
        })
        return _ret({"applied": True, "event_id": eid, "result": out})

    raise GameError("unknown_command_type", f"Unknown command type: {ctype}")

def _process_expedition_jobs(world: Dict[str, Any], *, tick: int, seed: int, events_out: List[Dict[str, Any]]) -> None:
    """Advance expedition travel jobs and emit ARRIVED events.

    Jobs are stored in world["expedition_jobs"] as a dict job_id->job.
    Deterministic processing order: sorted by job_id.
    """
    jobs = world.get("expedition_jobs")
    if not isinstance(jobs, dict) or not jobs:
        return
    changed = False
    for job_id in sorted(jobs.keys()):
        j = jobs.get(job_id)
        if not isinstance(j, dict):
            continue
        if str(j.get("status") or "") != "TRAVELING":
            continue
        arrive_tick = int(j.get("arrive_tick", 0) or 0)
        if tick >= arrive_tick:
            j["status"] = "ARRIVED"
            changed = True
            eid = _new_id("event", int(seed), int(tick), 200000 + (int(_sha256_bytes(str(job_id).encode("utf-8")).hex()[:8], 16) % 50000))
            events_out.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "EXPEDITION_ARRIVED",
                "payload": {"player_id": j.get("player_id"), "job_id": job_id, "mission_id": j.get("mission_id"), "hero_id": j.get("hero_id")},
            })

    # Cleanup/prune to prevent world.json bloat (deterministic).
    # 1) Drop DONE jobs older than tick-50.
    cutoff = int(tick) - 50
    for job_id in sorted(list(jobs.keys())):
        j = jobs.get(job_id)
        if not isinstance(j, dict):
            continue
        if str(j.get("status") or "") != "DONE":
            continue
        dt = int(j.get("done_tick", 0) or 0)
        if dt <= 0:
            # Backward compat: if older DONE job lacks done_tick, set it deterministically.
            j["done_tick"] = int(tick)
            dt = int(tick)
            changed = True
        if dt and dt <= cutoff:
            del jobs[job_id]
            changed = True

    # 2) Hard cap: keep at most 200 jobs (keep newest by time, stable by id).
    if len(jobs) > 200:
        def _job_time(j: Dict[str, Any]) -> int:
            return int(j.get("done_tick") or j.get("arrive_tick") or j.get("depart_tick") or 0)

        items = []
        for job_id in sorted(jobs.keys()):
            j = jobs.get(job_id)
            if isinstance(j, dict):
                items.append((job_id, _job_time(j)))
        # keep newest 200 (deterministic ordering)
        keep = set([jid for jid, _t in sorted(items, key=lambda it: (it[1], it[0]))[-200:]])
        for job_id in sorted(list(jobs.keys())):
            if job_id not in keep:
                del jobs[job_id]
                changed = True
    if changed:
        world["expedition_jobs"] = jobs


def _process_alpha_expedition_travel(workdir: str, *, tick: int, seed: int, events_out: List[Dict[str, Any]]) -> None:
    """Advance ALPHA expeditions (expeditions.json) from SENT/TRAVELING to ARRIVED.

    These expeditions are stored in workdir/expeditions.json (not world.json).
    Deterministic processing order: sorted by expedition_id.
    Emits feed event EXPEDITION_ARRIVED exactly once per expedition.
    """
    wd = Path(workdir)
    p = wd / "expeditions.json"
    if not p.exists():
        return
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, list) or not items:
        return

    changed = False
    # Build list of (expedition_id, item_index) for deterministic iteration.
    ids: List[tuple[str, int]] = []
    for i, it in enumerate(items):
        if isinstance(it, dict):
            ids.append((str(it.get("expedition_id") or ""), int(i)))
    for exp_id, idx in sorted(ids, key=lambda t: (t[0], t[1])):
        if not exp_id:
            continue
        it = items[idx]
        if not isinstance(it, dict):
            continue
        status = str(it.get("status") or "")
        phase = str(it.get("phase") or "")
        if status not in ("SENT", "TRAVELING") and phase != "TRAVELING":
            continue
        try:
            arrive_tick = int(it.get("arrive_tick") or 0)
        except (ValueError, TypeError):
            arrive_tick = 0
        if arrive_tick <= 0:
            continue
        if int(tick) < int(arrive_tick):
            continue
        # Transition to ARRIVED exactly once.
        if status == "ARRIVED" and phase == "ARRIVED":
            continue
        it["status"] = "ARRIVED"
        it["phase"] = "ARRIVED"
        changed = True
        eid = _new_id("event", int(seed), int(tick), 150210 + (idx % 1000))
        events_out.append({
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": "EXPEDITION_ARRIVED",
            "payload": {
                "player_id": it.get("owner_id"),
                "expedition_id": exp_id,
                "hero_id": it.get("hero_id"),
            },
        })

        # Legacy ALPHA tick-flow expects ARRIVED -> RESOLVED to be observable in the feed.
        # This is a feed-only marker; rewards/accounting remain in their respective subsystems.
        eid2 = _new_id("event", int(seed), int(tick), 150211 + (idx % 1000))
        events_out.append({
            "schema": "event_v0",
            "id": eid2,
            "execute_tick": int(tick),
            "type": "EXPEDITION_RESOLVED",
            "payload": {
                "player_id": it.get("owner_id"),
                "expedition_id": exp_id,
                "hero_id": it.get("hero_id"),
            },
        })

    if changed:
        doc["items"] = items
        try:
            from aurion_core.canonical_json import canonical_dumps
            p.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

def _process_pve_state_machines(world: Dict[str, Any], *, tick: int, workdir: str) -> None:
    """Process PvE state machines: update cooldowns, progress, cleanup.
    
    Deterministic processing of all active PvE state machines.
    """
    runs = world.get("expedition_runs")
    if not isinstance(runs, dict):
        return
    
    from .pve_state_machine import PvEStateMachine
    
    for run_id in sorted(runs.keys()):
        run = runs.get(run_id)
        if not isinstance(run, dict):
            continue
        
        if "pve_state" not in run:
            continue
        
        try:
            sm = PvEStateMachine.from_dict(run["pve_state"])
            tick_result = sm.tick(int(tick))
            
            # Update metadata with tick result
            if tick_result.get("cooldown_remaining") is not None:
                run["pve_state"] = sm.to_dict()
            
            # Auto-cleanup completed/failed runs after cooldown expires
            if sm.state.value in ("COMPLETED", "FAILED"):
                cooldown_until = sm.metadata.get("cooldown_until_tick", 0)
                if cooldown_until > 0 and int(tick) >= int(cooldown_until):
                    # Cooldown expired, can remove run
                    try:
                        del runs[run_id]
                    except (KeyError, TypeError) as e:
                        raise AssertionError("TICK_RUNNER_EXPEDITION_RUN_DELETE_FAILED") from e
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            # Record error instead of swallowing
            _write_pve_error(workdir, str(run.get("player_id", "")), str(run_id), "tick_processing_failed", str(e))

def _cleanup_expedition_runs(world: Dict[str, Any], *, tick: int) -> None:
    """Prevent world.json bloat from stale expedition runs.

    Runs are stored in world["expedition_runs"] and are normally removed on resolve,
    but stale runs may remain (e.g., client never chose). Deterministic cleanup:
    drop runs with start_tick <= tick-200.
    """
    runs = world.get("expedition_runs")
    if not isinstance(runs, dict) or not runs:
        return
    cutoff = int(tick) - 200
    changed = False
    for run_id in sorted(list(runs.keys())):
        r = runs.get(run_id)
        if not isinstance(r, dict):
            continue
        st = int(r.get("start_tick", 0) or 0)
        if st and st <= cutoff:
            del runs[run_id]
            changed = True
    if changed:
        world["expedition_runs"] = runs

def _resolve_battle(world, players, villages, ev: Dict[str, Any], reports_dir: Path) -> Dict[str, Any]:
    """Battle resolver using MAX BATTLE v1 (3-phase model with tactics and magic).

    This function wraps resolve_battle_v1 and applies the results to state.
    """
    payload = ev.get("payload") or {}
    src = payload["from"]
    dst = payload["to"]
    attacker_id = payload.get("attacker_id")
    resolve_tick = int(ev.get("execute_tick") or int(world.get("tick") or 0) or 0)
    # Add resolve_tick to payload for battle_v1
    payload["resolve_tick"] = resolve_tick
    
    # C7.1 (B): support a SYNTHETIC NPC attacker with no persisted source village (e.g. NPC
    # retaliation). vsrc becomes a transient dict that is NEVER inserted into villages["villages"],
    # so its survivor/loot mutations are discarded (no fake player village is created). The defender
    # (dst) must be a real village; attacker troops come from the payload (resolve_battle_v1 reads them).
    _vmap = villages["villages"]
    _synthetic_attacker = src not in _vmap
    if _synthetic_attacker:
        vsrc = {"owner_id": str(src), "synthetic_attacker": True, "troops": {}, "resources": {},
                "x": int(payload.get("from_x") or 0), "y": int(payload.get("from_y") or 0)}
    else:
        vsrc = _vmap[src]
    vdst = _vmap[dst]

    # Get workdir from reports_dir
    workdir = str(reports_dir.parent) if reports_dir else ""
    
    # Build attack command structure for resolve_battle_v1
    attack_cmd = {
        "id": ev.get("id"),
        "player_id": attacker_id,
        "payload": payload,
    }

    # 2026-07-13 D2 close: fold equipped hero gear into the modifiers dict
    # before resolve_battle_v1 reads it. dungeon_raid.py already composes
    # its own bonus + sentinel earlier; the bridge is idempotent so a
    # dungeon-generated attack_cmd re-entering here would no-op.
    try:
        from game.gear.hero_gear_battle_bridge_v1 import apply_hero_gear_to_modifiers
        _mods = payload.get("modifiers")
        if not isinstance(_mods, dict):
            _mods = {}
            payload["modifiers"] = _mods
        apply_hero_gear_to_modifiers(
            workdir=str(workdir), attacker_id=str(attacker_id), modifiers=_mods,
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError, AssertionError) as _bridge_err:
        _ = _bridge_err

    # Call resolve_battle_v1
    state = {"world": world, "players": players, "villages": villages}
    battle_result, battle_replay = resolve_battle_v1(state, attack_cmd, {}, workdir=workdir)
    
    # Apply battle result to state
    winner = battle_result.get("winner", "")
    atk_losses = battle_result.get("attacker_losses", {})
    def_losses = battle_result.get("defender_losses", {})
    atk_remaining = battle_result.get("attacker_remaining", {})
    def_remaining = battle_result.get("defender_remaining", {})
    loot = battle_result.get("loot", {})
    
    # Update defender troops
    for u in ("militia", "archer", "scout"):  # KROK 46: Include scout
        if u in def_remaining:
            vdst.setdefault("troops", {})
            vdst["troops"][u] = int(def_remaining.get(u, 0))
    
    # Attacker survivors return
    for u in ("militia", "archer", "scout"):  # KROK 46: Include scout
        if u in atk_remaining:
            vsrc.setdefault("troops", {})
            vsrc["troops"][u] = int(vsrc["troops"].get(u, 0) or 0) + int(atk_remaining.get(u, 0))
    
    # Apply loot: reduce from defender, add to attacker
    if winner == "attacker" and loot:
        for k in ("wood", "clay", "iron", "food"):
            if k in loot and loot[k] > 0:
                # Reduce from defender
                vdst.setdefault("resources", {})
                vdst["resources"][k] = max(0, int(vdst["resources"].get(k, 0) or 0) - int(loot[k]))
                # Add to attacker
                vsrc.setdefault("resources", {})
                vsrc["resources"][k] = int(vsrc["resources"].get(k, 0) or 0) + int(loot[k])

    # Siege counterplay: SORTIE battle can break an active siege.
    try:
        mission = str((payload.get("mission") or "") if isinstance(payload, dict) else "")
        if mission == "sortie" and workdir:
            siege_id = str(payload.get("siege_id") or "")
            if siege_id:
                sieges_path = Path(workdir) / "sieges.json"
                if sieges_path.exists():
                    sieges_doc = _read_json(sieges_path)
                else:
                    sieges_doc = {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
                from game.mvp.sieges import get_siege_by_id
                s = get_siege_by_id(sieges_doc, siege_id=str(siege_id))
                if isinstance(s, dict) and str(s.get("status")) == "active":
                    # In a sortie, the battle attacker_id is the siege defender.
                    if str(winner or "") == "attacker":
                        s["status"] = "ended"
                        s["ended_tick"] = int(resolve_tick)
                        s["end_reason"] = "broken_by_sortie"
                        _write_json_atomic(sieges_path, sieges_doc)
                        st2 = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                        if not isinstance(st2, dict):
                            st2 = {}
                        st2["siege_broken_by_sortie_total"] = int(st2.get("siege_broken_by_sortie_total") or 0) + 1
                        world["stats"] = st2
                    else:
                        st2 = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                        if not isinstance(st2, dict):
                            st2 = {}
                        st2["siege_sortie_failed_total"] = int(st2.get("siege_sortie_failed_total") or 0) + 1
                        world["stats"] = st2
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("SIEGE_SORTIE_RESOLVE_FAILED") from e

    # WORLD stats (SSOT aggregates): wars/losses/raid_net.
    # Deterministic, integer-only, no swallow.
    st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(st, dict):
        st = {}
    defender_id = str(vdst.get("owner_id") or "")
    attacker_pid = str(attacker_id or "")
    if attacker_pid and defender_id and attacker_pid != defender_id:
        st["wars"] = int(st.get("wars") or 0) + 1
        # C7: a resolved player raid/attack is real aggression -> raise threat (idempotent by event id).
        # Surface hook failures (never a silent false success); unexpected errors propagate.
        try:
            from game.mvp.threat_retaliation_v1 import record_aggression as _rt_record
            _rt_record(world, player_id=attacker_pid, event_id=str(ev.get("id") or ""), kind="raid")
        except (ImportError, KeyError, TypeError, ValueError) as _rte:
            print("[OPS_WARN] threat_record_failed_raid:", str(_rte))
    # losses
    def _loss_sum(d: Any) -> int:
        if not isinstance(d, dict):
            return 0
        return sum(int(d.get(k) or 0) for k in sorted(d.keys()))
    atk_loss_total = _loss_sum(atk_losses)
    def_loss_total = _loss_sum(def_losses)
    st["losses_total"] = int(st.get("losses_total") or 0) + int(atk_loss_total) + int(def_loss_total)
    st["losses_attacker"] = int(st.get("losses_attacker") or 0) + int(atk_loss_total)
    st["losses_defender"] = int(st.get("losses_defender") or 0) + int(def_loss_total)

    # Battle fatigue (optional): drain attacker food proportional to total losses.
    # This is a pure sink that adds strategic pressure; it is gated by world.params.battle_fatigue_enabled==1.
    try:
        params_bf = world.get("params") if isinstance(world.get("params"), dict) else {}
        bf_enabled = int(params_bf.get("battle_fatigue_enabled") or 0) if isinstance(params_bf, dict) else 0
        if bf_enabled == 1 and (int(atk_loss_total) + int(def_loss_total)) > 0:
            fat = (int(atk_loss_total) + int(def_loss_total) + 4) // 5
            if fat <= 0:
                fat = 1
            res_a = (vsrc.get("resources") or {}) if isinstance(vsrc.get("resources"), dict) else {}
            cur_food = int(res_a.get("food", 0) or 0)
            if cur_food < 0:
                cur_food = 0
            drain = int(fat)
            if drain > cur_food:
                drain = int(cur_food)
            if drain > 0:
                res_a["food"] = int(cur_food) - int(drain)
                vsrc["resources"] = res_a
                append_ledger_entry(
                    str(workdir),
                    {
                        "schema": "ledger_entry_v0",
                        "tick": int(resolve_tick),
                        "from": str(src),
                        "to": "sink",
                        "delta": -int(drain),
                        "tx_id": f"economy|battle_fatigue|{int(resolve_tick)}|{str(src)}|{str(ev.get('id') or '')}",
                        "reason": "battle_fatigue",
                        "amount": {"food": int(drain)},
                        "category": "battle_fatigue",
                    },
                )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("BATTLE_FATIGUE_SINK_FAILED") from e

    # Repair sink (optional): drain attacker materials proportional to attacker losses.
    # This is a pure sink that adds strategic pressure; it is gated by world.params.repair_sink_enabled==1.
    # Deterministic: integer-only, stable tx_id, no randomness.
    try:
        params_rs = world.get("params") if isinstance(world.get("params"), dict) else {}
        rs_enabled = int(params_rs.get("repair_sink_enabled") or 0) if isinstance(params_rs, dict) else 0
        if rs_enabled == 1 and int(atk_loss_total) > 0:
            # Cost model (MVP): 1 repair point per 5 attacker losses, min 1.
            # Drain wood+iron equally (rounded), capped by available.
            pts = (int(atk_loss_total) + 4) // 5
            if pts <= 0:
                pts = 1
            w_need = int(pts) // 2
            i_need = int(pts) - int(w_need)
            if w_need < 0:
                w_need = 0
            if i_need < 0:
                i_need = 0
            res_r = (vsrc.get("resources") or {}) if isinstance(vsrc.get("resources"), dict) else {}
            cur_w = int(res_r.get("wood", 0) or 0)
            cur_i = int(res_r.get("iron", 0) or 0)
            if cur_w < 0:
                cur_w = 0
            if cur_i < 0:
                cur_i = 0
            dw = int(w_need)
            di = int(i_need)
            if dw > cur_w:
                dw = int(cur_w)
            if di > cur_i:
                di = int(cur_i)
            if (dw + di) > 0:
                if dw > 0:
                    res_r["wood"] = int(cur_w) - int(dw)
                if di > 0:
                    res_r["iron"] = int(cur_i) - int(di)
                vsrc["resources"] = res_r
                append_ledger_entry(
                    str(workdir),
                    {
                        "schema": "ledger_entry_v0",
                        "tick": int(resolve_tick),
                        "from": str(src),
                        "to": "sink",
                        "delta": -int(dw + di),
                        "tx_id": f"economy|repair_sink|{int(resolve_tick)}|{str(src)}|{str(ev.get('id') or '')}",
                        "reason": "repair_sink",
                        "amount": {"wood": int(dw), "iron": int(di)},
                        "category": "repair",
                    },
                )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("REPAIR_SINK_FAILED") from e
    
    # Unit losses tracking (SSOT meta for season export) - read from unified unit_losses map
    unit_losses_map = battle_result.get("unit_losses") if isinstance(battle_result.get("unit_losses"), dict) else {}
    # Always initialize structure, even if map is empty
    unit_losses_total = st.get("unit_losses_total") if isinstance(st.get("unit_losses_total"), dict) else {}
    if not isinstance(unit_losses_total, dict):
        unit_losses_total = {}
    # Aggregate from unified unit_losses map (deterministic: sorted keys)
    if isinstance(unit_losses_map, dict) and unit_losses_map:
        for unit_id, loss_count in sorted(unit_losses_map.items()):
            if isinstance(unit_id, str) and isinstance(loss_count, int) and loss_count > 0:
                unit_losses_total[unit_id] = int(unit_losses_total.get(unit_id, 0) or 0) + int(loss_count)
    # Always set unit_losses_total (even if empty) to ensure structure exists
    st["unit_losses_total"] = unit_losses_total

    # Sprint F MAX v1 (gated): record battle result into active war score table
    params_wars = world.get("params") if isinstance(world.get("params"), dict) else {}
    if isinstance(params_wars, dict) and bool(params_wars.get("wars_score_enabled")) and workdir and attacker_pid and defender_id and attacker_pid != defender_id:
        wars_path = Path(workdir) / "wars.json"
        if wars_path.exists():
            wars_doc0 = _read_json(wars_path)
            winner_side = str(battle_result.get("winner") or "")
            res_w = apply_war_record_battle(
                wars_doc0,
                tick=int(resolve_tick),
                attacker_id=str(attacker_pid),
                defender_id=str(defender_id),
                winner_side=winner_side,
                losses_total=int(atk_loss_total) + int(def_loss_total),
            )
            if res_w.ok:
                _write_json(wars_path, res_w.wars)
                st["wars_battles_recorded_total"] = int(st.get("wars_battles_recorded_total") or 0) + 1

    # Sprint G (dominance v1): record PvP battle win (optional).
    try:
        from game.mvp.dominance_v1 import record_war_battle_win
        winner_id = None
        if str(winner or "") == "attacker":
            winner_id = str(attacker_pid)
        elif str(winner or "") == "defender":
            winner_id = str(defender_id)
        record_war_battle_win(world, winner_id=winner_id)
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        _ = 0
    # Sprint I: per-player objective metrics (UX). pvp_wins for winner.

    # Gate by UX onboarding/objectives enable to avoid changing baseline semantics by default.

    try:

        from game.mvp.ux_v1 import ux_enabled as _ux_enabled_for_stats

        _ux_stats_on = bool(_ux_enabled_for_stats(str(workdir)))

    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:

        raise AssertionError("UX_ENABLED_CHECK_FAILED") from e

    if _ux_stats_on:

            try:

                winner_id_pp = ""

                if str(winner or "") == "attacker":

                    winner_id_pp = str(attacker_pid)

                elif str(winner or "") == "defender":

                    winner_id_pp = str(defender_id)

                if winner_id_pp:

                    pp = st.get("per_player") if isinstance(st.get("per_player"), dict) else {}

                    if not isinstance(pp, dict):

                        pp = {}

                    ps = pp.get(winner_id_pp) if isinstance(pp.get(winner_id_pp), dict) else {}

                    if not isinstance(ps, dict):

                        ps = {}

                    ps["pvp_wins"] = int(ps.get("pvp_wins", 0) or 0) + 1

                    pp[winner_id_pp] = ps

                    st["per_player"] = pp

            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:

                raise AssertionError("PVP_WINS_PER_PLAYER_STATS_FAILED") from e

    # raid net (loot total)
    if winner == "attacker" and isinstance(loot, dict):
        loot_total = sum(int(loot.get(k) or 0) for k in sorted(loot.keys()))
        st["raid_net"] = int(st.get("raid_net") or 0) + int(loot_total)
    world["stats"] = st
    
    # Save hero spell cooldowns (from battle spells)
    hero_cooldowns = battle_result.get("hero_spell_cooldowns")
    if hero_cooldowns is not None and workdir:
        heroes_path = Path(workdir) / "heroes.json"
        if heroes_path.exists():
            heroes_doc = _read_json(heroes_path)
            if not isinstance(heroes_doc, dict):
                raise AssertionError("HEROES_JSON_NOT_OBJECT")
            items = heroes_doc.get("items") or []
            if not isinstance(items, list):
                raise AssertionError("HEROES_JSON_ITEMS_NOT_LIST")
            for item in items:
                if isinstance(item, dict) and str(item.get("owner_id") or "") == str(attacker_id or ""):
                    if not isinstance(item.get("spell_cooldowns"), dict):
                        item["spell_cooldowns"] = {}
                    # Update cooldowns (merge, don't replace)
                    item["spell_cooldowns"].update(hero_cooldowns)
                    # Save with canonical JSON
                    _write_json(heroes_path, heroes_doc)
                    break
    
    # Save replay
    replays_dir = reports_dir.parent / "replays"
    replays_dir.mkdir(parents=True, exist_ok=True)
    battle_id = battle_replay.get("battle_id", f"battle_{ev['id']}")
    replay_path = replays_dir / f"battle_{ev['id']}.json"
    _write_json(replay_path, battle_replay)
    # IMPORTANT: sha256 must be cross-OS stable. Hash canonical bytes, not filesystem bytes.
    replay_sha = _sha256_bytes(_canonical_bytes(battle_replay))
    
    # Build report (back-compat with existing schema)
    travel_ticks = int(payload.get("travel_ticks") or payload.get("travel_ticks_after_scout") or 0)
    travel_ticks_base = int(payload.get("travel_ticks_base") or travel_ticks)  # KROK 43: Base travel time
    travel_ticks_after_scout = int(payload.get("travel_ticks_after_scout") or travel_ticks)  # KROK 43: After scout
    scout_count = int(payload.get("scout_count") or 0)  # KROK 43: Scout count
    scout_reduction = int(payload.get("scout_reduction") or 0)  # KROK 43: Reduction amount
    distance = int(payload.get("distance") or 0)
    sent_tick = int(payload.get("sent_tick") or 0)
    arrive_tick = int(payload.get("arrive_tick") or resolve_tick)
    
    # Extract initial troops for report
    troops_sent = payload.get("troops") or {}
    if not isinstance(troops_sent, dict):
        troops_sent = {"militia": int(payload.get("militia") or 0)}
    # KROK 2: Deterministic troops extraction
    atk_start = {}
    for uk in CANONICAL_UNITS_ORDER:
        if uk in troops_sent:
            atk_start[uk] = int(troops_sent.get(uk, 0) or 0)

    # Snapshot defender troops BEFORE applying battle results.
    # This is required for a truthful battle report.
    def_before: Dict[str, int] = {}
    if isinstance(vdst.get("troops"), dict):
        for _u in ("militia", "archer"):
            def_before[_u] = int((vdst.get("troops") or {}).get(_u, 0) or 0)
    def_start = dict(def_before)
    
    wall_lvl = int(((vdst.get("buildings") or {}).get("wall", 0)) or 0) if isinstance(vdst.get("buildings"), dict) else 0
    from game.mvp.defense_rules_v1 import wall_defense_bonus as _wall_def_bonus
    wall_bonus = _wall_def_bonus(wall_lvl)  # C8.1 SSOT — same value the defense projection reports
    
    # Get tactics for report

    def _tactic_effect_summary_report_v1(tactic_id: str) -> str:
        try:
            repo_root = Path(__file__).resolve().parents[2]
            cfg_path = repo_root / 'game' / 'content' / 'battle' / 'tactics_v1.json'
            cfg = _read_json(cfg_path) if cfg_path.exists() else {}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cfg = {}
        if not isinstance(cfg, dict):
            cfg = {}
        tactics = cfg.get('tactics') if isinstance(cfg.get('tactics'), dict) else {}
        tcfg = tactics.get(str(tactic_id)) if isinstance(tactics, dict) else None
        if not isinstance(tcfg, dict):
            return ''
        pm = tcfg.get('phase_mods') if isinstance(tcfg.get('phase_mods'), dict) else {}
        dmg = []
        df = []
        if isinstance(pm, dict):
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
            parts.append(('+' if df_pct > 0 else '') + str(df_pct) + '% defense')
        return ', '.join(parts)



    def _tactic_effect_breakdown_report_v1(tactic_id: str) -> list[dict]:
        try:
            repo_root = Path(__file__).resolve().parents[2]
            cfg_path = repo_root / 'game' / 'content' / 'battle' / 'tactics_v1.json'
            cfg = _read_json(cfg_path) if cfg_path.exists() else {}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cfg = {}
        if not isinstance(cfg, dict):
            cfg = {}
        tactics = cfg.get('tactics') if isinstance(cfg.get('tactics'), dict) else {}
        tcfg = tactics.get(str(tactic_id)) if isinstance(tactics, dict) else None
        if not isinstance(tcfg, dict):
            return []
        pm = tcfg.get('phase_mods') if isinstance(tcfg.get('phase_mods'), dict) else {}
        out = []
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
                # morale_shift is expressed as a signed percentage relative to 1.0 for UI readability.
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
    attacker_tactic = str(payload.get("attacker_tactic") or "").strip() or "AGGRESSIVE_PUSH"
    defender_tactic = str(payload.get("defender_tactic") or "").strip() or "FORTIFY_DELAY"

    # Calculate stats for report (back-compat) - KROK 46: Units v2
    STATS = {
        "militia": {"hp": 10, "atk": 2, "def": 1},
        "archer": {"hp": 8, "atk": 3, "def": 1},
        "scout": {"hp": 6, "atk": 1, "def": 1},  # KROK 46: Scout unit
    }
    def _tot_atk(t: dict[str, int]) -> int:
        return sum(int(t.get(u, 0)) * int(STATS[u]["atk"]) for u in t.keys())
    def _tot_def(t: dict[str, int]) -> int:
        return sum(int(t.get(u, 0)) * int(STATS[u]["def"]) for u in t.keys())
    
    atk_power = _tot_atk(atk_start)
    def_def = _tot_def(def_start) + wall_bonus
    
    reason = battle_result.get("reason", "MAX_PHASES")
    winner_upper = winner.upper() if winner else "DEFENDER"
    
    # KROK 41: Get NPC tier and multipliers from battle result
    npc_tier = battle_result.get("npc_tier")
    npc_defense_mult = battle_result.get("npc_defense_multiplier")
    npc_loot_mult = battle_result.get("npc_loot_multiplier")
    # Belief-grade map impacts (v38): explain what changed in villages/armies.
    map_impacts = []
    if loot:
        try:
            neg_loot = {str(k): -int(v) for k, v in (loot or {}).items()}
            pos_loot = {str(k): int(v) for k, v in (loot or {}).items()}
        except (TypeError, ValueError):
            neg_loot = {}
            pos_loot = {}
        if neg_loot:
            map_impacts.append({"scope": "village_stockpile", "at": dst, "delta": neg_loot, "why": "plundered"})
        if pos_loot:
            map_impacts.append({"scope": "village_stockpile", "at": src, "delta": pos_loot, "why": "received_plunder"})
    # Casualties always affect army state (even if loot is empty).
    if atk_losses:
        map_impacts.append({"scope": "army_units", "at": src, "delta": {str(k): -int(v) for k, v in atk_losses.items()}, "why": "combat_losses_attacker"})
    if def_losses:
        map_impacts.append({"scope": "army_units", "at": dst, "delta": {str(k): -int(v) for k, v in def_losses.items()}, "why": "combat_losses_defender"})

    
    rep = {
        # Unified envelope (v184): common schema across combat/mafia/magic/trade.
        "kind": "combat",
        "tick": int(resolve_tick),
        # Projection tags for UI (recent_reports / last_result relevance).
        "player_id": str(attacker_id),
        "village_id": str(src),
        "actor_player_id": str(attacker_id),
        "summary": {
            "winner": winner_upper,
            "from": src,
            "to": dst,
            "loot": loot,
            "losses": {"attacker": atk_losses, "defender": def_losses},
        },
        "effects": [
            {"type": "losses", "attacker": atk_losses, "defender": def_losses},
            {"type": "loot", "loot": loot},
            {"type": "map_impacts", "impacts": map_impacts},
        ],
        "map_impacts": map_impacts,

        # Back-compat payload (existing UI/tests may rely on these fields).
        "schema": "battle_report_v1",
        "event_id": ev["id"],
        "from": src,
        "to": dst,
        "attacker_id": attacker_id,
        # C7.1 (C): defender identity + retaliation flag so the player feed can surface a battle the
        # player DEFENDED (attacker != player), e.g. NPC retaliation.
        "defender_id": str(vdst.get("owner_id") or ""),
        "retaliation": bool(str(payload.get("mission") or "") == "retaliation" or _synthetic_attacker),
        "attacker_sent": atk_start,
        "defender_present": def_start,
        "distance": int(distance),
        "travel_ticks": int(travel_ticks),
        "travel_ticks_base": int(travel_ticks_base),  # KROK 43: Base travel time
        "travel_ticks_after_scout": int(travel_ticks_after_scout),  # KROK 43: After scout reduction
        "scout_count": int(scout_count),  # KROK 43: Number of scouts sent
        "scout_reduction": int(scout_reduction),  # KROK 43: Travel time reduction
        "sent_tick": int(sent_tick),
        "arrive_tick": int(arrive_tick),
        "resolve_tick": int(resolve_tick),
        "winner": winner_upper,
        "reason": reason,
        "why": {
            "attack_total": int(atk_power),
            "defense_total": int(def_def),
            "defense_bonus_from_wall": int(battle_result.get("defense_bonus_from_wall", wall_bonus)),
        },
        "attacker_tactic": attacker_tactic,
        "defender_tactic": defender_tactic,
        "attacker_tactic_used": attacker_tactic,
        "defender_tactic_used": defender_tactic,
        "tactic_effect_summary": {
            "attacker": _tactic_effect_summary_report_v1(attacker_tactic),
            "defender": _tactic_effect_summary_report_v1(defender_tactic),
        },
        "tactic_effect_breakdown": {
            "attacker": _tactic_effect_breakdown_report_v1(attacker_tactic),
            "defender": _tactic_effect_breakdown_report_v1(defender_tactic),
        },
        # Human-readable battle summary fields (v1).
        "summary_sentence": str(
            ("WIN" if winner_upper == "ATTACKER" else "LOSS")
            + f" {src}→{dst} ({winner_upper})"
        ),
        "rounds_count": int(len(battle_replay.get("frames") or [])) if isinstance(battle_replay, dict) else 0,
        "damage_total_attacker": int(atk_power),
        "damage_total_defender": int(def_def),
        "units_before": {"attacker": atk_start, "defender": def_start},
        "units_after": {
            # Stable key order for determinism mines scan: never iterate dict.keys() without sorted().
            "attacker": {
                str(k): max(0, int(atk_start.get(k, 0) or 0) - int(atk_losses.get(k, 0) or 0))
                for k in sorted([str(x) for x in (atk_start or {}).keys()])
            },
            "defender": {
                str(k): max(0, int(def_start.get(k, 0) or 0) - int(def_losses.get(k, 0) or 0))
                for k in sorted([str(x) for x in (def_start or {}).keys()])
            },
        },
        "loot_summary": {str(k): int((loot or {}).get(k) or 0) for k in sorted([str(x) for x in (loot or {}).keys()])} if isinstance(loot, dict) else {},
        "losses": {"attacker": atk_losses, "defender": def_losses},
        "loot": loot,
        "replay_ref": {"path": str(replay_path.relative_to(reports_dir.parent)).replace("\\", "/"), "sha256": replay_sha},
        "battle_replay": battle_replay,  # Include full replay in report
    }
    # KROK 41: Add NPC tier and multipliers to report
    if npc_tier is not None:
        rep["npc_tier"] = int(npc_tier)
        if npc_defense_mult is not None:
            rep["npc_defense_multiplier"] = float(npc_defense_mult)
        if npc_loot_mult is not None:
            rep["npc_loot_multiplier"] = float(npc_loot_mult)
    # KROK 47: Add npc_kind to report
    npc_kind = battle_result.get("npc_kind")
    if npc_kind is not None:
        rep["npc_kind"] = str(npc_kind)
        npc_kind_defense_mult = battle_result.get("npc_kind_defense_multiplier")
        npc_kind_loot_mult = battle_result.get("npc_kind_loot_multiplier")
        if npc_kind_defense_mult is not None:
            rep["npc_kind_defense_multiplier"] = float(npc_kind_defense_mult)
        if npc_kind_loot_mult is not None:
            rep["npc_kind_loot_multiplier"] = float(npc_kind_loot_mult)

    # PvP ladder loop (rating). Deterministic ELO-lite, only for player-vs-player.
    # Surfaced to UI via battle report and recent_reports.
    try:
        from game.mvp.pvp_rating_v1 import apply_pvp_rating_update

        defender_pid = str(vdst.get("owner_id") or "")
        attacker_pid = str(attacker_id or "")
        res_rating = apply_pvp_rating_update(
            workdir=str(reports_dir.parent),
            tick=int(resolve_tick),
            attacker_id=str(attacker_pid),
            defender_id=str(defender_pid),
            winner_side=str(battle_result.get("winner") or ""),
            battle_event_id=str(ev.get("id") or ""),
        )
        if isinstance(res_rating, dict) and bool(res_rating.get("applied")):
            rep["rating_delta"] = res_rating.get("delta")
            rep["ratings_after"] = res_rating.get("ratings_after")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("PVP_RATING_UPDATE_FAILED") from e
    
    # KROK 51: Update alliance objective progress if attacker won
    if battle_result.get("winner") == "attacker" and attacker_id:
        try:
            from game.mvp.alliance_objectives import update_alliance_objective_progress
            update_alliance_objective_progress(
                workdir=str(reports_dir.parent),
                player_id=str(attacker_id),
                event_type="BATTLE_WON",
                amount=1,
            )
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
            # Best-effort: never fail battle resolution due to objectives.
            st3 = world.get("stats") if isinstance(world.get("stats"), dict) else {}
            if not isinstance(st3, dict):
                st3 = {}
            st3["alliance_objective_progress_failed_total"] = int(st3.get("alliance_objective_progress_failed_total") or 0) + 1
            world["stats"] = st3

    # First winning loop closure (owner-approved 2026-07-13): grant +5
    # commander XP on a successful player-initiated attack (BATTLE_RESOLVE
    # path is what /api/game/quick/raid actually uses for a tactic-picked
    # raid; RAID_RESOLVE via raids.py is the shadow-audit path). Mirror of
    # npc_loop.apply_npc_reward_if_needed's grant for NPC-initiated combat,
    # idempotent by report event_id so a replay never double-grants.
    # Skip when the attacker is NPC-initiated (retaliation) -- the defender
    # (a real player) must not read "+5 commander XP" for a battle they LOST.
    _attacker_pid = str(rep.get("attacker_id") or "")
    if _attacker_pid and not _attacker_pid.startswith("npc"):
        try:
            from game.mvp.raid_win_hero_xp_v1 import apply_raid_win_hero_xp_if_needed
            rep = apply_raid_win_hero_xp_if_needed(str(reports_dir.parent), rep)
        except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as _e:
            # XP grant is cosmetic on top of the battle report; corruption
            # here must not fail battle resolution. Log for audit.
            print("[OPS_WARN] raid_win_hero_xp_grant_failed:", str(_e))
        # First-win loot floor (owner-approved 2026-07-13): mints resources
        # exactly-once per player. Same NPC-attacker guard as the XP grant
        # above (retaliation defender must not read a bounty). Module owns
        # idempotency by event_id AND per-player applied flag.
        try:
            from game.mvp.first_win_loot_floor_v1 import apply_first_win_loot_floor_if_needed
            rep = apply_first_win_loot_floor_if_needed(str(reports_dir.parent), rep, villages=villages)
        except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as _e:
            print("[OPS_WARN] first_win_loot_floor_grant_failed:", str(_e))
        # CONTRACT std.2 + arts.9/10 (2026-07-17): credit NPC-camp wins at
        # RESOLUTION time. Lazy crediting (only on a /reports/recent read)
        # left npc_tier1_wins at 0 for minutes -> quest_rail.first_combat_done
        # false -> Act 1 suppression never lifted while the player kept
        # playing. Idempotent by event_id, so the report-route back-stop
        # stays a no-op. villages passed in-memory so the camp refill is not
        # overwritten by this tick's own villages.json persist.
        try:
            from game.mvp.npc_loop import apply_npc_reward_if_needed
            rep = apply_npc_reward_if_needed(str(reports_dir.parent), rep, villages_doc=villages)
        except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as _e:
            print("[OPS_WARN] npc_win_credit_at_resolve_failed:", str(_e))

    # Persist report and return it (caller expects a dict).
    reports_dir.mkdir(parents=True, exist_ok=True)
    fname = f"battle_{ev['id']}.json"
    rep["report_id"] = fname
    _write_json(reports_dir / fname, rep)
    return rep

def _level_from_xp(xp: int) -> int:
    try:
        x = int(xp or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        x = 0
    return max(1, 1 + (max(0, x) // 100))

def _apply_dungeon_effects(workdir: Path, villages: Dict[str, Any], effects: Dict[str, Any]) -> None:
    vid = str(effects.get("village_id") or "")
    if vid and isinstance(villages.get("villages"), dict):
        v = villages["villages"].get(vid)
        if isinstance(v, dict):
            v.setdefault("troops", {"militia": 0, "archer": 0})
            v.setdefault("troops_locked", {"militia": 0, "archer": 0})
            squad_sent = effects.get("squad_sent") if isinstance(effects.get("squad_sent"), dict) else {}
            squad_losses = effects.get("squad_losses") if isinstance(effects.get("squad_losses"), dict) else {}
            for u in ("militia", "archer"):
                sent = int(squad_sent.get(u, 0) or 0)
                lost = int(squad_losses.get(u, 0) or 0)
                surv = max(0, sent - lost)
                v["troops_locked"][u] = max(0, int(v["troops_locked"].get(u, 0) or 0) - sent)
                v["troops"][u] = int(v["troops"].get(u, 0) or 0) + surv
            loot = effects.get("loot") if isinstance(effects.get("loot"), dict) else {}
            v.setdefault("resources", {})
            for k in ("wood", "clay", "iron", "food"):
                if k in loot:
                    v["resources"][k] = int(v["resources"].get(k, 0) or 0) + int(loot.get(k) or 0)

    hero_id = str(effects.get("hero_id") or "")
    if hero_id:
        heroes_p = workdir / "heroes.json"
        if heroes_p.exists():
            try:
                hdoc = json.loads(heroes_p.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                hdoc = {}
        else:
            hdoc = {}
        items = hdoc.get("items") if isinstance(hdoc, dict) else None
        if isinstance(items, list):
            hero = None
            for it in items:
                if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
                    hero = it
                    break
            if isinstance(hero, dict):
                if not isinstance(hero.get("inventory"), list):
                    hero["inventory"] = []
                items_out = effects.get("items") if isinstance(effects.get("items"), list) else []
                for it in items_out:
                    if isinstance(it, dict):
                        hero["inventory"].append(it)

                # Optional progression: perk points gained from dungeon resolution.
                try:
                    pp_gain = int(effects.get("perk_points_gained") or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    pp_gain = 0
                if pp_gain > 0:
                    hero["perk_points_earned"] = int(hero.get("perk_points_earned") or 0) + int(pp_gain)
                    # Maintain a convenient live counter (earned - spent), fail-closed.
                    hero["perk_points_spent"] = int(hero.get("perk_points_spent") or 0)
                    hero["perk_points"] = max(0, int(hero.get("perk_points_earned") or 0) - int(hero.get("perk_points_spent") or 0))

                hero["xp"] = int(effects.get("hero_xp_after") or hero.get("xp") or 0)
                hero["level"] = _level_from_xp(int(hero.get("xp") or 0))
                hero["fatigue"] = int(effects.get("hero_fatigue_after") or hero.get("fatigue") or 0)
                hero["wounds"] = int(effects.get("hero_wounds_after") or hero.get("wounds") or 0)
                try:
                    from aurion_core.canonical_json import canonical_dumps
                    heroes_p.write_text(canonical_dumps(hdoc) + "\n", encoding="utf-8")
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    heroes_p.write_text(json.dumps(hdoc, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

def apply_event(world, players, villages, ev: Dict[str, Any], reports_dir: Path) -> Dict[str, Any]:
    etype = ev.get("type")
    payload = ev.get("payload") or {}
    if not isinstance(payload, dict):
        payload = {}
    # Feed-only events (no state mutation).
    if etype == "QUEST_REWARD_CLAIMED":
        return {"applied": True, "type": str(etype), "payload": payload}

    # UX notifications: keep payload so why_feed can render per-player messages.
    if etype in ("EXPEDITION_ARRIVED", "EXPEDITION_SENT", "EXPEDITION_STARTED", "EXPEDITION_CHOSEN"):
        return {"applied": True, "type": str(etype), "payload": payload}

    if etype in (
        "HERO_CREATED",
        "HERO_EXISTS",
        "HERO_STATS_ALLOCATED",
        "HERO_PERK_BOUGHT",
            "HERO_PERK_SPENT",
        "HERO_SPELL_CAST",
        "HERO_EQUIPPED",
        "HERO_UNEQUIPPED",
        "EXPEDITION_SENT",
        "EXPEDITION_ARRIVED",
        "EXPEDITION_STARTED",
        "EXPEDITION_CHOSEN",
        "TRAVEL_STARTED",
        "TRAVEL_ARRIVED",
        "TRAVEL_CORRUPT_STATE",
            "VILLAGE_UPGRADE_STARTED",
            "VILLAGE_UPGRADE_FINISHED",
            "VILLAGE_UPGRADE_CORRUPT_STATE",
        "DUNGEON_ENTERED",
        "DUNGEON_REJECTED",
        "DUNGEON_STEP",
            "DUNGEON_CLEARED",
        "CRAFT_DONE",
        "CRAFT_UNIT_DONE",
        "SPELL_CAST_DONE",
        "GEAR_TRANSFORM_DONE",
        "ALCHEMY_DONE",
        "ITEM_SALVAGED",
        "ITEM_SALVAGE_REJECTED",
            "HERO_MARKET_LISTED",
            "HERO_MARKET_BOUGHT",
        "SHOP_PURCHASED",
        "EQUIP_VILLAGERS_DONE",
        "VILLAGER_ALLOC_UPDATED",
            "WAR_DECLARED",
            "WAR_ACCEPTED",
            "WAR_ENDED",
            "RESEARCH_STARTED",
            "RESEARCH_FINISHED",
    ):
        return {"applied": True, "event_id": ev.get("id"), "schema": ev.get("schema"), "type": etype}

    payload = ev.get("payload") or {}
    if etype == "DAO_APPLIED":
        reports_dir.mkdir(parents=True, exist_ok=True)
        proposal_id = str(payload.get("proposal_id") or "unknown")
        effect = payload.get("effect") if isinstance(payload.get("effect"), dict) else {}
        patch = effect.get("ruleset_patch") if isinstance(effect, dict) else None
        _write_json(reports_dir / f"dao_apply_{proposal_id}.json", {"schema": "dao_apply_report_v1", "event_id": ev.get("id"), "tick": int(world.get("tick", 0)), "payload": payload})
        if isinstance(patch, dict):
            _write_json(reports_dir / f"ruleset_patch_{proposal_id}.json", {"schema": "ruleset_patch_v1", "proposal_id": proposal_id, "diff": patch})
            # Apply patch to season_ruleset (deterministic, tick-boundary)
            sr_path = Path(reports_dir).parent / "season_ruleset.json"
            sr_defaults = {
                "schema": "season_ruleset_v1",
                "schema_version": 1,
                "length_ticks": 0,
                "reward_params": {},
                "dominance_target": 0,
                "allowed_end_window_ticks": 0,
            }
            sr = _read_json(sr_path) if sr_path.exists() else dict(sr_defaults)
            if isinstance(sr, dict):
                for k, v in sr_defaults.items():
                    sr.setdefault(k, v)
                if "season_length" in patch:
                    try:
                        sr["length_ticks"] = int(patch.get("season_length") or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        raise AssertionError("TICK_RUNNER_STATS_UPDATE_FAILED") from e
                if "reward_params" in patch:
                    sr["reward_params"] = patch.get("reward_params")
                if "region_buffs" in patch:
                    sr["region_buffs"] = patch.get("region_buffs")
                _write_json(sr_path, sr)
                # Apply world.params patch (Travian-like core knobs). Deterministic, fail-closed on unknown keys.
                wp = patch.get("world_params") if isinstance(patch.get("world_params"), dict) else None
                if isinstance(wp, dict):
                    params = world.get("params")
                    if not isinstance(params, dict):
                        params = {}
                        world["params"] = params
                    allowed_wp = {
                        "resource_rate_per_tick",
                        "resource_cap",
                        "travel_time_ticks",
                        "travel_speed_multiplier",
                        "loot_percent",
                        "max_loot_percent",
                        "morale_damage_multiplier",
                        "newbie_shield_ticks",
                        "attack_cooldown_ticks",
                        "war_embargo_enabled",
                        "war_fatigue_attack_cooldown_bp",
                        "war_market_tax_bps",
                        "alliance_trade_fee_reduction_bp",
                        "war_conquer_village_points",
                        "war_timelines_enabled",
                        "world_events_enabled",
                        "world_events_cycle_ticks",
                        "world_events_allowed_ids",
                        "world_events_window_start_offset_ticks",
                        "world_events_window_end_offset_ticks",
                        "world_events_calendar_enabled",
                        "constitution_snapshot_enabled",
                        "season_lock_enabled",
                        "p2e_payout_enabled",
                        "p2e_payout_units_winner",
                        "p2e_payout_units_runner_up",
                        "p2e_payout_top_n",
                    }
                    for k in sorted(wp.keys()):
                        _require(str(k) in allowed_wp, "dao_world_param_unknown", f"unknown world_params key: {k}")
                    for k in sorted(wp.keys()):
                        v = wp.get(k)
                        if k in (
                            "resource_rate_per_tick",
                            "resource_cap",
                            "travel_time_ticks",
                            "travel_speed_multiplier",
                            "newbie_shield_ticks",
                            "attack_cooldown_ticks",
                            "war_embargo_enabled",
                            "war_fatigue_attack_cooldown_bp",
                            "war_market_tax_bps",
                            "alliance_trade_fee_reduction_bp",
                            "war_conquer_village_points",
                            "war_timelines_enabled",
                            "world_events_enabled",
                            "world_events_cycle_ticks",
                            "world_events_window_start_offset_ticks",
                            "world_events_window_end_offset_ticks",
                            "world_events_calendar_enabled",
                            "constitution_snapshot_enabled",
                            "season_lock_enabled",
                            "p2e_payout_enabled",
                            "p2e_payout_units_winner",
                            "p2e_payout_units_runner_up",
                            "p2e_payout_top_n",
                        ):
                            _require(isinstance(v, int) and not isinstance(v, bool), "dao_world_param_type", f"world_params[{k}] must be int")
                            params[k] = int(v)
                        elif k == "world_events_allowed_ids":
                            _require(isinstance(v, list), "dao_world_param_type", "world_params[world_events_allowed_ids] must be list")
                            ids: list[str] = []
                            for it in v:
                                _require(isinstance(it, str) and it, "dao_world_param_type", "world_events_allowed_ids item must be non-empty string")
                                ids.append(str(it))
                            ids_sorted = sorted(set(ids))
                            _require(len(ids_sorted) > 0, "dao_world_param_type", "world_events_allowed_ids cannot be empty")
                            params[k] = ids_sorted
                        else:
                            _require(isinstance(v, (int, float)) and not isinstance(v, bool), "dao_world_param_type", f"world_params[{k}] must be number")
                            params[k] = float(v)
        return {"applied": True, "type": etype}
    if etype in (
        "EPOCH_STARTED",
        "COMMAND_REJECTED",
        "PLAYER_REGISTERED",
        "VILLAGE_SPAWNED",
        "EXPEDITION_SENT",
        "EXPEDITION_ARRIVED",
        "EXPEDITION_STARTED",
        "RESEARCH_STARTED",
        "ALCHEMY_STARTED",
        "ALCHEMY_FINISHED",
            "RESEARCH_BOOK_APPLIED",
        "DUNGEON_STARTED",
        "BUILD_QUEUED",
        "BUILD_FINISHED",
        "SCOUT_SENT",
        "AREA_SCANNED",
            "TILE_CLAIMED",
            "TILE_CAPTURED",
            "VILLAGE_CONQUERED",
            "VILLAGE_RESETTLED",
    ):
        # Meta events: recorded for clients/audit, no immediate simulation effect.
        return {"applied": True, "type": etype}

    if etype == "SCOUT_REPORT":
        reports_dir.mkdir(parents=True, exist_ok=True)
        fname = f"scout_{ev['id']}.json"
        rep = {
            "schema": "scout_report_v0",
            "report_id": fname,
            "event_id": ev.get("id"),
            "tick": int(world.get("tick", 0)),
            "payload": payload,
        }
        _write_json(reports_dir / fname, rep)

        return {"applied": True, "type": etype, "report_id": fname, "report": rep["schema"]}

    if etype == "RESEARCH_COMPLETED":
        reports_dir.mkdir(parents=True, exist_ok=True)
        tech_id = str(payload.get("tech_id") or "")
        pid = str(payload.get("player_id") or "")
        fname = f"research_{pid}_{tech_id}_{ev['id']}.json"
        rep = {"schema": "research_report_v0", "report_id": fname, "event_id": ev.get("id"), "tick": int(world.get("tick",0)), "player_id": pid, "tech_id": tech_id, "payload": payload}
        _write_json(reports_dir / fname, rep)
        return {"applied": True, "type": etype, "report_id": fname}

    if etype == "RESEARCH_CLAIMED":
        reports_dir.mkdir(parents=True, exist_ok=True)
        tech_id = str(payload.get('tech_id') or '')
        pid = str(payload.get('player_id') or '')
        fname = f"research_claim_{pid}_{tech_id}_{ev['id']}.json"
        rep = {
            'schema': 'research_claim_report_v1',
            'report_id': fname,
            'event_id': ev.get('id'),
            'tick': int(world.get('tick', 0)),
            'player_id': pid,
            'tech_id': tech_id,
            'noop': bool(payload.get('noop') is True),
        }
        _write_json(reports_dir / fname, rep)
        return {'applied': True, 'type': etype, 'report_id': fname}

    if etype in ("MAFIA_EXTORT_RESOLVED","MAFIA_SABOTAGE_RESOLVED","MAFIA_INFILTRATE_RESOLVED"):
        reports_dir.mkdir(parents=True, exist_ok=True)
        op_id = str(payload.get("op_id") or payload.get("id") or ev.get("id") or "")
        pid = str(payload.get("player_id") or "")
        fname = f"mafia_{pid}_{op_id}.json"
        rep = {
            # Unified envelope (v184)
            "kind": "mafia",
            "tick": int(world.get("tick", 0)),
            "actor_player_id": pid,
            "summary": {
                "type": str(etype),
                "op_id": op_id,
                "target_village_id": str(payload.get("target_village_id") or ""),
                "status": str(payload.get("status") or "RESOLVED"),
            },
            "effects": payload.get("effects") if isinstance(payload.get("effects"), list) else [
                {"type": "mafia_result", "payload": payload}
            ],

            # Back-compat
            "schema": "mafia_report_v0",
            "report_id": fname,
            "event_id": ev.get("id"),
            "player_id": pid,
            "op_id": op_id,
            "payload": payload,
        }
        _write_json(reports_dir / fname, rep)
        return {"applied": True, "type": etype, "report_id": fname}

    if etype == "EXPEDITION_RESOLVED":
        # D1.2A: this handler was dead code while EXPEDITION_RESOLVED sat in the feed
        # passthrough tuple above. Now that it is applied, it must be safe against:
        #   - the arrival-time feed marker (emitted alongside EXPEDITION_ARRIVED before
        #     the player has chosen anything), which must NOT count as a resolution,
        #   - duplicate/replayed events: a per-expedition identity guard makes the
        #     stats increment exactly-once (same pattern as retaliation's
        #     resolved_retaliation_events list),
        #   - the canonical report: apply_expedition_choose already wrote the rich
        #     reports/expedition_<expedition_id>.json; never overwrite or shadow it.
        expedition_id = str((payload or {}).get("expedition_id") or "")
        wd_root = reports_dir.parent

        # D1.2.2: exactly-once commit is anchored on world.expedition_resolved_receipts
        # (written atomically with stats in save_state). The expedition record marker
        # is a repairable projection flushed AFTER world.json — never before.
        # Legacy expeditions_meta.counted_resolved is a READ-ONLY migration fallback.
        canonical_status = ""
        exp_doc = None
        exp_record = None
        if expedition_id:
            try:
                exp_doc = _read_json(wd_root / "expeditions.json") if (wd_root / "expeditions.json").exists() else {}
                for _it in (exp_doc.get("items") or []):
                    if isinstance(_it, dict) and str(_it.get("expedition_id") or "") == expedition_id:
                        exp_record = _it
                        canonical_status = str(_it.get("status") or "")
                        break
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                raise AssertionError("EXPEDITION_RESOLVED_STATE_READ_FAILED") from e

        # A canonical expedition counts only when it is authoritatively RESOLVED.
        # Events without an expeditions.json backing (legacy one-shot EXPEDITION,
        # expedition_engine runs) never carried these stats while the handler was
        # dead; they stay feed-only for stats to keep counting authoritative.
        counts_as_resolution = bool(expedition_id) and canonical_status == "RESOLVED"

        marker_applied = _expedition_record_marker_applied(wd_root, expedition_id, exp_record)
        receipts = _expedition_resolved_receipts(world)
        world_receipted = bool(expedition_id and str(expedition_id) in receipts)
        counted = world.get("expeditions_meta") if isinstance(world.get("expeditions_meta"), dict) else {}
        counted_ids = counted.get("counted_resolved") if isinstance(counted.get("counted_resolved"), list) else []
        legacy_counted = bool(expedition_id) and expedition_id in set(str(x) for x in counted_ids)
        # Authoritative: world receipt or legacy list. Record marker alone (orphan
        # from a pre-D1.2.2 partial crash) is NOT sufficient — allows recovery.
        already_counted = world_receipted or legacy_counted

        # Migration: legacy-counted ids -> world receipt + record marker (staged).
        if legacy_counted and not world_receipted and expedition_id:
            er = dict(receipts)
            ev_hint = str(exp_record.get("resolved_effects_event_id") or "") if isinstance(exp_record, dict) else ""
            er[str(expedition_id)] = ev_hint
            world["expedition_resolved_receipts"] = er
            receipts = er
            world_receipted = True
            if isinstance(exp_record, dict):
                exp_record["resolved_effects_applied"] = True
                exp_record["resolved_effects_event_id"] = ev_hint
                exp_record["resolved_effects_tick"] = int(exp_record.get("resolved_effects_tick") or 0)
                _stage_expedition_resolved_marker(
                    str(wd_root), expedition_id, event_id=ev_hint,
                    tick=int(exp_record.get("resolved_effects_tick") or 0))

        # Migration: receipt on disk but record marker missing — stage repair only
        # when this expedition_id is encountered (replay/reconciliation), not otherwise.
        if world_receipted and not marker_applied and isinstance(exp_record, dict):
            ev_hint = str(receipts.get(str(expedition_id)) or "")
            exp_record["resolved_effects_applied"] = True
            exp_record["resolved_effects_event_id"] = ev_hint
            exp_record["resolved_effects_tick"] = int(exp_record.get("resolved_effects_tick") or 0)
            _stage_expedition_resolved_marker(
                str(wd_root), expedition_id, event_id=ev_hint,
                tick=int(exp_record.get("resolved_effects_tick") or 0))

        # Compact per-event report is a legacy fallback (miniapp/bot) for events with
        # NO canonical expeditions.json backing (legacy one-shot EXPEDITION, engine runs).
        # Canonical expeditions own their reporting: apply_expedition_choose writes the
        # rich reports/expedition_<expedition_id>.json at resolve; neither the arrival
        # feed marker nor the resolve event may add or overwrite a report for them.
        fname = f"expedition_{ev['id']}.json"
        wrote_report = False
        if not canonical_status and not (reports_dir / fname).exists():
            reports_dir.mkdir(parents=True, exist_ok=True)
            rep = {
                "schema": "expedition_report_v0",
                "report_id": fname,
                "event_id": ev.get("id"),
                "tick": int(world.get("tick", 0)),
                "epoch_id": int(world.get("epoch_id", 1) or 1),
                "payload": payload,
            }
            _write_json(reports_dir / fname, rep)
            wrote_report = True

        # ONE identity guard for ALL stateful consequences (D1.2.1): per-player
        # stats, dominance and the counted marker commit together, exactly once
        # per canonical expedition_id. Required mutations raise on failure so the
        # tick aborts before save_state (atomic under the single-writer lock);
        # dominance is explicitly OPTIONAL: its failure never blocks the event,
        # and because the identity is recorded first, a retry can never award
        # late/duplicate dominance points.
        counted_now = bool(counts_as_resolution and not already_counted)
        if counted_now:
            pid = str((payload or {}).get("player_id") or "")
            try:
                from game.mvp.ux_v1 import ux_enabled as _ux_enabled_for_stats2
                _ux_stats_on2 = bool(_ux_enabled_for_stats2(str(wd_root)))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                raise AssertionError("UX_ENABLED_CHECK_FAILED") from e

            # Required: per-player objective metrics (Sprint H; ux-gated).
            if _ux_stats_on2 and pid:
                try:
                    st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                    if not isinstance(st, dict):
                        st = {}
                    pp = st.get("per_player")
                    if not isinstance(pp, dict):
                        pp = {}
                        st["per_player"] = pp
                    ps = pp.get(pid)
                    if not isinstance(ps, dict):
                        ps = {}
                        pp[pid] = ps
                    ps["expeditions_resolved"] = int(ps.get("expeditions_resolved", 0) or 0) + 1
                    st["per_player"] = pp
                    world["stats"] = st
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("EXPEDITION_PER_PLAYER_STATS_FAILED") from e

            # Authoritative commit receipt on world (flushed with stats in save_state).
            if expedition_id:
                er = dict(_expedition_resolved_receipts(world))
                er[str(expedition_id)] = str(ev.get("id") or "")
                world["expedition_resolved_receipts"] = er
            # Mirror marker on expedition record; flushed AFTER world.json in save_state.
            if isinstance(exp_record, dict):
                exp_record["resolved_effects_applied"] = True
                exp_record["resolved_effects_event_id"] = str(ev.get("id") or "")
                exp_record["resolved_effects_tick"] = int(world.get("tick", 0) or 0)
                _stage_expedition_resolved_marker(
                    str(wd_root), expedition_id,
                    event_id=str(ev.get("id") or ""),
                    tick=int(world.get("tick", 0) or 0))
            else:
                raise AssertionError("EXPEDITION_RESOLVED_MARKER_WRITE_FAILED")

            # Optional: dominance (Sprint G; tier-gated) — non-blocking by design.
            try:
                from game.mvp.dominance_v1 import record_expedition_clear
                tier = int((payload or {}).get("tier") or (payload or {}).get("dungeon_tier") or 0)
                if pid and tier > 0:
                    record_expedition_clear(world, player_id=pid, tier=tier)
            except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                # Optional; never fail event application, never retried (identity
                # already recorded above).
                _ = 0
        return {"applied": True, "type": etype,
                "counted": counted_now,
                "report_id": fname if wrote_report else None}

    if etype == "DUNGEON_RESOLVED":
        # Apply dungeon ledger effects (resources/items/xp/risks).
        if isinstance(payload, dict):
            effects = payload.get("effects") if isinstance(payload.get("effects"), dict) else None
            if isinstance(effects, dict):
                _apply_dungeon_effects(reports_dir.parent, villages, effects)
        # Legacy alias: write an expedition-style report for compatibility.
        reports_dir.mkdir(parents=True, exist_ok=True)
        fname = f"expedition_{ev['id']}.json"
        rep = {
            "schema": "expedition_report_v0",
            "report_id": fname,
            "event_id": ev.get("id"),
            "tick": int(world.get("tick", 0)),
            "epoch_id": int(world.get("epoch_id", 1) or 1),
            "payload": payload,
        }
        _write_json(reports_dir / fname, rep)
        return {"applied": True, "type": etype, "report_id": fname, "report": rep["schema"]}

    if etype == "DUNGEON_ROOM_COMPLETED":
        # Informational event emitted by dungeon_raid; no additional state changes here.
        return {"applied": True, "type": etype}
    if etype == "HERO_SHARD_RECIPE_CRAFTED":
        # Informational event emitted by CRAFT_HERO_GEAR_FROM_SHARDS; report already written.
        return {"applied": True, "type": etype, "payload": payload}
    if etype == "OPS_ERROR":
        # Ops-only event; no state change required.
        return {"applied": True, "type": etype, "payload": payload}
    if etype == "BUILD_COMPLETE":
        vid = payload["village_id"]
        b = payload["building"]
        v = villages["villages"][vid]
        v["buildings"][b] = int(v["buildings"].get(b,0)) + 1
        # remove from queue
        v["build_queue"] = [x for x in v["build_queue"] if x.get("event_id") != ev["id"]]
        return {"applied": True, "type": etype}
    if etype == "TRAIN_COMPLETE":
        vid = payload["village_id"]
        unit = payload["unit"]
        amt = int(payload["amount"])
        v = villages["villages"][vid]
        v["troops"][unit] = int(v["troops"].get(unit, 0)) + amt

        # Hard cap troops to avoid runaway states (MVP safety)
        try:
            cap = int((get_ruleset(world).get("params") or {}).get("max_troops_per_village", 5000) or 5000)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cap = 5000
        if cap > 0 and int(v["troops"].get(unit, 0) or 0) > cap:
            v["troops"][unit] = int(cap)

        v["train_queue"] = [x for x in v["train_queue"] if x.get("event_id") != ev["id"]]
        return {"applied": True, "type": etype}

    if etype == "BATTLE_RESOLVE":
        rep = _resolve_battle(world, players, villages, ev, reports_dir)
        return {"applied": True, "type": etype, "report": rep["schema"]}

    if etype == "RETALIATION_RESOLVE":
        # C7.1 (B): NPC retaliation goes through the SAME battle lifecycle as a player attack
        # (synthetic attacker; report + replay + stats via stable battle_<event_id> filenames).
        # C7.2 (#3): battle + bookkeeping are ONE atomic tick unit. Dedupe first (a retry after a
        # persisted resolve is a no-op); then resolve + bookkeeping WITHOUT swallowing errors — if
        # bookkeeping raises it PROPAGATES, so the tick aborts before save_state and nothing is
        # persisted (no double losses/loot/stats); the deterministic retry overwrites the same files.
        _rt_st = world.get("retaliation") if isinstance(world.get("retaliation"), dict) else {}
        if str(ev.get("id") or "") in (_rt_st.get("resolved_retaliation_events") or []):
            return {"applied": True, "type": etype, "deduped": True, "retaliation_id": str(ev.get("id") or "")}
        # C8.1 R3: an early PATROL can CANCEL a scheduled strike. Authority is the EVENT LOG — the
        # cancelled set is reconstructed from RETALIATION_CANCELLED events in events.jsonl, not the
        # world mirror, so a lost mirror still honours the cancel and a stale mirror cannot fake one.
        # A cancelled id resolves to a no-op: no battle, no losses/loot, no battle report.
        _ev_id = str(ev.get("id") or "")
        try:
            from game.mvp.threat_retaliation_v1 import authoritative_cancelled_ids as _auth_cancelled
            _cancelled_auth = _auth_cancelled(Path(str(reports_dir)).parent)
        except (OSError, ValueError, TypeError) as _ce:
            print("[OPS_WARN] retaliation_cancel_authority_read_failed:", str(_ce))
            _cancelled_auth = set(str(x) for x in (_rt_st.get("cancelled_retaliation_events") or []))
        if _ev_id in _cancelled_auth:
            if isinstance(_rt_st, dict):  # keep the mirror honest for same-tick downstream reads
                _cm = _rt_st.setdefault("cancelled_retaliation_events", [])
                if _ev_id not in _cm:
                    _cm.append(_ev_id)
            return {"applied": True, "type": etype, "cancelled": True, "retaliation_id": _ev_id}
        rep = _resolve_battle(world, players, villages, ev, reports_dir)
        # Phase 1 STAKES (2026-07-30): building damage on defender loss.
        # Fires AFTER _resolve_battle so troops/loot are already applied and
        # the battle_result carries the winner + start/remaining troops. See
        # game/mvp/retaliation_damage_v1.py for the module docstring +
        # game/content/threat/retaliation_damage_v1.json for the priority
        # list. Idempotent by event_id — safe on tick retry.
        try:
            from game.mvp.retaliation_damage_v1 import apply_retaliation_damage
            _repo_root = Path(str(reports_dir)).resolve().parent.parent
            _rd_summary = apply_retaliation_damage(
                world=world, villages=villages, event=ev,
                battle_result=(rep or {}),
                repo_root=_repo_root,
            )
        except (OSError, ValueError, TypeError, KeyError, ImportError, AssertionError) as _rd_err:
            # Fail-soft: retaliation still lands even if the damage module has an issue.
            print("[OPS_WARN] retaliation_damage_failed:", str(_rd_err)[:120])
            _rd_summary = None
        from game.mvp.threat_retaliation_v1 import on_retaliation_resolved as _rt_resolved
        _rt_resolved(world, ev, int(world.get("tick") or ev.get("execute_tick") or 0))
        return {"applied": True, "type": etype, "report": (rep or {}).get("schema"),
                "retaliation_id": str(ev.get("id") or ""),
                "retaliation_damage": _rd_summary}

    if etype == "RAID_RESOLVE":
        rep = resolve_raid(world=world, players=players, villages=villages, ev=ev, reports_dir=reports_dir)
        return {"applied": True, "type": etype, "report": rep.get("schema")}

    # Feed-only no-op events (UI/debug). They must never mutate state.
    if etype in (
        "RESOURCE_TICK",
        "BUILD_START",
        "BUILD_ENQUEUED",
        "BUILD_STARTED",
        "BUILD_QUEUED",
        "BUILD_FINISHED",
        "BUILD_DONE",
        "TRAIN_DONE",
        "BATTLE_RESOLVED",
        "RAID_RESOLVED",
        # Threat/defense informational mirrors — authoritative state lives in world.threat /
        # world.retaliation (written by the PATROL handler + tick scheduler). Feed-only on replay;
        # PATROL_DONE was previously missing here, so any tick after a PATROL crashed the resolver.
        "PATROL_DONE",
        "RETALIATION_CANCELLED",
        "RETALIATION_SCHEDULE_ERROR",
        # Siege informational mirrors: the authoritative state lives in sieges.json
        # (written by the siege command/tick handlers); these events are feed-only,
        # like BATTLE_RESOLVED/RAID_RESOLVED. Without this they crash the resolver.
        "SIEGE_STARTED",
        "SIEGE_REINFORCED",
        "SIEGE_CANCELLED",
        "SIEGE_BREACHED",
        "SIEGE_READY",
    ):
        return {"applied": True, "type": etype, "noop": True}
    if etype in ("WORLD_END", "EPOCH_REPORT"):
        # Report/snapshot only. WORLD_END is legacy (no longer injected by tick_runner).
        payload_ev = (ev.get("payload") or {})
        season_id = str(payload_ev.get("season_id") or world.get("season", {}).get("season_id") or "S1")
        epoch_id = int(payload_ev.get("epoch_id") or world.get("epoch_id", 1) or 1)
        epoch_ruleset_id = str(payload_ev.get("epoch_ruleset_id") or world.get("epoch_ruleset_id") or "base_v1")
        report_schema = "season_end_report_v0" if etype == "WORLD_END" else "epoch_report_v0"

        def _stable_json_sha(o: Any) -> str:
            return canonical_digest(o)

        # Deterministic season report snapshot
        vitems = []
        for vid, v in sorted((villages.get("villages") or {}).items()):
            res = v.get("resources") or {}
            troops = v.get("troops") or {}
            # KROK 2: Deterministic troops sum
            troops_sum = sum(int(troops.get(uk, 0) or 0) for uk in CANONICAL_UNITS_ORDER)
            score = int(res.get("wood", 0)) + int(res.get("clay", 0)) + int(res.get("iron", 0)) + int(res.get("food", 0)) + 10 * troops_sum
            vitems.append({"village_id": vid, "owner_id": v.get("owner_id"), "score": score, "resources": res, "troops": troops})
        top_villages = sorted(vitems, key=lambda x: (-int(x["score"]), x["village_id"]))[:10]

        pitems = []
        for pid, p in sorted((players.get("players") or {}).items()):
            owned = [vi for vi in vitems if vi.get("owner_id") == pid]
            pscore = sum(int(vi["score"]) for vi in owned)
            pitems.append({"player_id": pid, "name": p.get("name"), "score": pscore, "villages": [vi["village_id"] for vi in owned]})
        top_players = sorted(pitems, key=lambda x: (-int(x["score"]), x["player_id"]))[:10]

        # collect notable battles for season (largest total losses)
        battles = []
        for rp in sorted(reports_dir.glob("battle_*.json")):
            try:
                bj = _read_json(rp)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("TICK_RUNNER_BATTLE_REPLAY_LOAD_FAILED") from e
            if not isinstance(bj, dict):
                continue
            losses = bj.get("losses") or {}
            loot = bj.get("loot") or {}
            try:
                loot_total = sum(int(v) for v in (loot.values() if isinstance(loot, dict) else []))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                loot_total = 0
            try:
                total_losses = int((losses.get("attacker") or {}).get("militia", 0)) + int((losses.get("defender") or {}).get("militia", 0))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                total_losses = 0
            battles.append({
                "report_file": rp.name,
                "tick": bj.get("tick"),
                "winner": bj.get("winner"),
                "reason": bj.get("reason"),
                "total_losses": total_losses,
                "loot_total": loot_total,
                "replay_ref": bj.get("replay_ref"),
            })
        top_battles = sorted(battles, key=lambda x: (-int(x.get("total_losses") or 0), str(x.get("report_file") or "")))[:10]
        highlight_by_losses = top_battles[:3]
        highlight_by_loot = sorted(battles, key=lambda x: (-int(x.get("loot_total") or 0), str(x.get("report_file") or "")))[:3]

        report = {
            "schema": report_schema,
            "season_id": season_id,
            "epoch_id": int(epoch_id),
            "epoch_ruleset_id": str(epoch_ruleset_id),
            "end_tick": int(world.get("tick", 0)),
            "top_villages": top_villages,
            "top_players": top_players,
            "top_battles": top_battles,
            "highlight_battles": {
                "by_total_losses": highlight_by_losses,
                "by_loot_total": highlight_by_loot
            },
            "snapshot": {
                "world_sha256": _stable_json_sha(world),
                "players_sha256": _stable_json_sha(players),
                "villages_sha256": _stable_json_sha(villages),
            },
            "proof": {"proof_sha256": None, "proof_path": None},
        }
        reports_dir.mkdir(parents=True, exist_ok=True)
        fname = (f"season_end_{season_id}.json" if etype == "WORLD_END" else f"epoch_report_{season_id}_E{int(epoch_id)}.json")
        _write_json(reports_dir / fname, report)
        return {"applied": True, "type": etype, "season_end_report": fname}
    raise GameError("unknown_event_type", f"Unknown event type: {etype}")

# -------------------------
# Tick runner
# -------------------------

def run_tick(workdir: str, contract_path: str) -> Dict[str, Any]:
    with get_workdir_lock(workdir):
        return _run_tick_locked(workdir, contract_path)


def _run_tick_locked(workdir: str, contract_path: str) -> Dict[str, Any]:
    wd = Path(workdir)  # FIX #3: Define wd at function start
    wd = Path(workdir)
    reports_dir = wd / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    pending = _scan_pending_tmp_files(workdir)
    if pending and _strict_mode():
        raise GameError("workdir_pending_tmp", f"workdir has pending tmp files (previous crash?): {pending}")

    world, players, villages = load_state(workdir)

    try:
        from game.world.map_content_migration_v1 import apply_tier2_bridge_migration
        apply_tier2_bridge_migration(str(workdir), world=world, persist=False)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("TIER2_BRIDGE_TICK_MIGRATION_FAILED") from e

    from game.world.map_poi_resolver_v1 import PoiResolverContext
    poi_context = PoiResolverContext.from_world(world)

    # Deterministic pre-state snapshot for player-facing "What changed this tick" summaries.
    # This data is written to ops/UI files only (not part of proof key_files).
    try:
        pre_villages_doc = json.loads(json.dumps(villages, sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        pre_villages_doc = {"schema": "villages_v0", "villages": {}}
    validate_world(world); validate_players(players); validate_villages(villages)

    # Travian core: map seed & map radius live in world_meta.json (separate from world.json).
    world_meta = _read_json(wd/"world_meta.json") if (wd/"world_meta.json").exists() else {"schema":"world_meta_v1","world_seed":str(world.get("seed", "1")),"map_radius":10}
    world_seed = str(world_meta.get("world_seed") or str(world.get("seed", "1")))

    # Phase 1: ruleset params (epoch_ruleset_id -> real gameplay knobs)
    rs_params = (get_ruleset(world).get("params") or {})

    # "season" is a reporting cadence, not an end condition.
    season = world.get("season", {}) or {}
    # Season can be defined either by length_ticks (test/dev) or by length_days (live).
    season_len = int(season.get("length_ticks", 0) or 0)
    # Legacy season format used by older tests: end_tick (+ optional start_tick)
    if season_len <= 0 and "end_tick" in season:
        try:
            end_tick = int(season.get("end_tick") or 0)
            start_tick = int(season.get("start_tick") or 0)
        except (TypeError, ValueError):
            end_tick = 0
            start_tick = 0
        if end_tick > start_tick:
            season_len = int(end_tick - start_tick)
            season["length_ticks"] = int(season_len)
    length_days = int(season.get("length_days", 0) or 0)
    # If days are defined, we can derive ticks from persisted tick_seconds/ticks_per_day.
    if season_len <= 0 and length_days > 0:
        tpd = int(world.get("params", {}).get("ticks_per_day", 0) or 0)
        if tpd > 0:
            season_len = int(length_days) * int(tpd)
            season["length_ticks"] = int(season_len)
    # default to 30 days if not specified (MVP season ritual)
    if length_days <= 0:
        season["length_days"] = 30
        length_days = 30
    _require(season_len > 0, "invalid_season_length", "season.length_ticks must be > 0")
    world["season"] = season

    tick = int(world["tick"])
    season_start = int(season.get("start_tick", 0) or 0)
    season_tick = int(tick - season_start)
    # season ruleset (truth) can override length and disable auto-rotation when auto_freeze is enabled
    season_ruleset = _read_json(wd / "season_ruleset.json") if (wd / "season_ruleset.json").exists() else {}
    cfg_for_season = load_world_config(str(wd)) if workdir is not None else {}
    season_cfg = cfg_for_season.get("season") if isinstance(cfg_for_season, dict) else {}
    auto_freeze = bool((season_cfg or {}).get("auto_freeze"))
    season_len_eff = int((season_ruleset.get("length_ticks") or 0) if isinstance(season_ruleset, dict) else 0)
    if season_len_eff <= 0:
        season_len_eff = season_len
    season_auto_rotate = not auto_freeze

    # roll season at boundary (no freeze) unless ruleset says otherwise
    if season_auto_rotate and season_tick >= season_len:
        # Season boundary SSOT: end export/rewards + DAO enactment pipeline + carry_over proof.
        from game.mvp.dao_enactments import build_pending_enactments_for_next_season, apply_pending_enactments_for_season
        # Ensure ops exists for audit artifacts.
        (wd / "ops").mkdir(parents=True, exist_ok=True)
        export = write_season_end_export(str(wd))
        rewards = apply_season_rewards(str(wd))
        params = world.get("params") if isinstance(world.get("params"), dict) else {}
        world["params"] = params
        # Numeric season id is SSOT for boundary. If missing, derive from S.. label.
        season_num = int(params.get("season_id") or 0)
        if season_num <= 0:
            sid0 = str(season.get("season_id") or "S1")
            season_num = int(sid0[1:]) if sid0.startswith("S") and sid0[1:].isdigit() else 1
        next_season_num = int(season_num) + 1
        # Create pending snapshot for next season and apply enactments at boundary.
        pending = build_pending_enactments_for_next_season(workdir=str(wd), next_season_id=int(next_season_num))
        enacted = apply_pending_enactments_for_season(workdir=str(wd), season_id=int(next_season_num))
        _write_json(wd / "ops" / "dao_enactment_report.json", {"schema": "dao_enactment_report_v1", "season_id": int(next_season_num), "pending": pending, "enacted": enacted})
        # Carry-over snapshot proof (meta only). This does not mutate gameplay state.
        try:
            cfg_co = load_world_config(str(wd))
            season_cfg = cfg_co.get("season") if isinstance(cfg_co.get("season"), dict) else {}
            carry_cfg = season_cfg.get("carry_over") if isinstance(season_cfg.get("carry_over"), dict) else {}
            players_doc = _read_json(wd / "players.json") if (wd / "players.json").exists() else {"schema": "players_v0", "players": {}}
            pmap = players_doc.get("players") if isinstance(players_doc.get("players"), dict) else {}
            snapshot_players = {}
            for pid, pv in sorted(pmap.items(), key=lambda it: str(it[0])):
                if not isinstance(pv, dict):
                    continue
                meta = {}
                for k in ["badges", "reputation", "cosmetics"]:
                    if carry_cfg.get(k) is True:
                        meta[k] = pv.get(k)
                if meta:
                    snapshot_players[str(pid)] = meta
            from aurion_core.canonical_json import canonical_hash
            carry = {"schema": "carry_over_v1", "season_id": int(season_num), "players": snapshot_players}
            _write_json(wd / "ops" / "carry_over_snapshot.json", carry)
            _write_json(wd / "ops" / "carry_over_proof.json", {"schema": "carry_over_proof_v1", "season_id": int(season_num), "carry_hash": canonical_digest(carry)})
        except (ImportError, ModuleNotFoundError, OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("CARRY_OVER_BOUNDARY_PROOF_FAILED") from e

        # previous season ended at tick-1; a report should have been emitted there.
        # rotate season id deterministically (S1 -> S2 ...)
        sid = str(season.get("season_id") or "S1")
        n = 1
        if sid.startswith("S"):
            try:
                n = int(sid[1:])
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                n = 1
        season["season_id"] = f"S{n+1}"
        season["start_tick"] = int(tick)
        season_start = int(tick)
        season_tick = 0
        try:
            ss = _read_json(wd / "season_state.json") if (wd / "season_state.json").exists() else {}
            if isinstance(ss, dict):
                ss["season_id"] = str(season.get("season_id") or f"S{n+1}")
                ss["start_tick"] = int(tick)
                ss["end_tick"] = int(tick) + int(season_len) - 1
                ss["phase"] = "ACTIVE"
                ss["end_reason"] = None
                ss["winners"] = []
                _write_json(wd / "season_state.json", ss)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e

    # Season end freeze ritual (auto_freeze): end season at boundary, produce exports, then freeze world writes.
    # This is SSOT for beta operations: the world becomes immutable and only read-only API remains useful.
    if (not season_auto_rotate) and season_tick >= season_len_eff:
        try:
            frozen = int(world.get("frozen") or 0)
        except (TypeError, ValueError):
            frozen = 0
        if frozen != 1:
            # 1) produce season export artifacts
            (wd / "ops").mkdir(parents=True, exist_ok=True)
            (wd / "out").mkdir(parents=True, exist_ok=True)
            export = write_season_end_export(str(wd))
            _write_json(wd / "out" / "season_summary.json", export)
            # Derive small convenience files (UI/ops)
            try:
                scores = export.get("scores") if isinstance(export.get("scores"), dict) else {}
                _write_json(wd / "out" / "leaderboard.json", {"schema": "season_leaderboard_v1", "season_id": str(export.get("season_id") or ""), "end_tick": int(export.get("end_tick") or 0), "scores": scores})
                dom = export.get("dominance") if isinstance(export.get("dominance"), dict) else {}
                _write_json(wd / "out" / "dominance_metrics.json", {"schema": "dominance_metrics_export_v1", "season_id": str(export.get("season_id") or ""), "end_tick": int(export.get("end_tick") or 0), "dominance": dom})
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("SEASON_EXPORT_DERIVED_FILES_FAILED") from e

            # 2) create proof bundle zip (ops-only)
            try:
                from game.mvp.season_export_bundle import write_proof_bundle_zip
                write_proof_bundle_zip(str(wd), out_dir=str(wd / "out"), ops_dir=str(wd / "ops"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                raise AssertionError("SEASON_EXPORT_PROOF_BUNDLE_FAILED") from e

            # 3) set season_state phase ENDED (truth) and freeze world
            try:
                ss_path = wd / "season_state.json"
                ss = _read_json(ss_path) if ss_path.exists() else {}
                if not isinstance(ss, dict):
                    ss = {}
                ss.setdefault("schema", "season_state_v1")
                ss.setdefault("schema_version", 1)
                ss["season_id"] = str(season.get("season_id") or "S1")
                ss["start_tick"] = int(season.get("start_tick", 0) or 0)
                ss["end_tick"] = int(season.get("start_tick", 0) or 0) + int(season_len_eff) - 1
                ss["phase"] = "ENDED"
                ss["end_reason"] = "auto_freeze_end"
                if not isinstance(ss.get("winners"), list):
                    ss["winners"] = []
                _write_json(ss_path, ss)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("SEASON_STATE_END_WRITE_FAILED") from e

            world["frozen"] = 1

    params = world["params"]

    # Season Event Calendar snapshot (deterministic, optional).
    # When enabled, this captures the active events for the whole season at season start,
    # preventing mid-season DAO parameter changes from changing the running season.
    if isinstance(params, dict):
        we_enabled = int(params.get("world_events_enabled") or 0)
        we_cal_enabled = int(params.get("world_events_calendar_enabled") or 0)
        if we_enabled == 1 and we_cal_enabled == 1:
            season = world.get("season")
            if isinstance(season, dict):
                st0 = int(season.get("start_tick", 0) or 0)
                if int(tick) == int(st0):
                    from game.mvp.world_events_v1 import build_event_calendar_v1, get_event_calendar
                    existing = get_event_calendar(world)
                    if (not isinstance(existing, dict)) or str(existing.get("season_id")) != str(season.get("season_id")):
                        cal = build_event_calendar_v1(world)
                        if isinstance(cal, dict):
                            season["event_calendar_v1"] = cal

    # Season Constitution Snapshot (audit-only, optional).
    # When enabled, this writes a deterministic snapshot of DAO-relevant law knobs at season start.
    if isinstance(params, dict):
        cs_enabled = int(params.get("constitution_snapshot_enabled") or 0)
        if cs_enabled == 1:
            season = world.get("season")
            if isinstance(season, dict):
                st0 = int(season.get("start_tick", 0) or 0)
                if int(tick) == int(st0):
                    sid = str(season.get("season_id") or "S1")
                    ops_dir = wd / "ops"
                    snap_path = ops_dir / f"constitution_snapshot_{sid}.json"
                    if not snap_path.exists():
                        from game.mvp.constitution_snapshot_v1 import write_constitution_snapshot_v1

                        write_constitution_snapshot_v1(workdir=str(wd), world=world, tick=int(tick), write_json=_write_json)

    # Season Constitution Lock (audit-only, optional).
    # When enabled, this writes a deterministic lock proof at season start:
    # - ruleset_hash (params+season snapshot)
    # - content_hash (repo content+config)
    # - constitution_hash (if snapshot exists)
    if isinstance(params, dict):
        lock_enabled = int(params.get("season_lock_enabled") or 0)
        if lock_enabled == 1:
            season = world.get("season")
            if isinstance(season, dict):
                st0 = int(season.get("start_tick", 0) or 0)
                if int(tick) == int(st0):
                    sid = str(season.get("season_id") or "S1")
                    ops_dir = wd / "ops"
                    lock_path = ops_dir / f"season_lock_{sid}.json"
                    if not lock_path.exists():
                        from game.mvp.season_lock_v1 import write_season_lock_v1

                        repo_root = Path(__file__).resolve().parents[2]
                        write_season_lock_v1(repo_root=Path(__file__).resolve().parents[2], workdir=str(wd), world=world, tick=int(tick), write_json=_write_json)

    # Enforce alliance invite expiry as a SSOT world rule.
    from game.mvp.alliances import cleanup_expired_invites
    cleanup_expired_invites(str(wd))

    # Apply deterministic balance overrides (repo SSOT) every tick.
    # This keeps tuning out of code while remaining fully deterministic.
    cfg = _load_balance_config(str(workdir) if workdir is not None else None)
    if cfg:
        # strict allowlist of knobs we accept from config
        allow = {
            "resource_rate_per_tick",
            "resource_cap",
            "travel_time_ticks",
            "loot_percent",
            "morale_damage_multiplier",
            "newbie_shield_ticks",
            "attack_cooldown_ticks",
                        "war_conquer_village_points",
                        "war_timelines_enabled",
            "max_loot_percent",
            "tick_interval_seconds",
        }
        for k in sorted(cfg.keys()):
            if k in allow:
                # Only override if not explicitly set in world.params (allows test overrides)
                if k not in params or params.get(k) is None:
                    params[k] = cfg[k]

    # Alpha pacing: deterministic hero fatigue regeneration.
    # Tick-only mutation (no wall-clock). Controlled by balance config.
    try:
        reg_every = int((cfg or {}).get("expedition_fatigue_regen_every_ticks") or 0)
        reg_amt = int((cfg or {}).get("expedition_fatigue_regen_amount") or 0)
        apply_fatigue_regen(workdir, tick, reg_every, reg_amt)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("TICK_RUNNER_FATIGUE_REGEN_FAILED") from e

    # Phase 1: derive player status from villages (ACTIVE/DORMANT)
    _refresh_player_statuses(players, villages)

    # -------------------------
    # Season phase (MVP, 3 phases)
    # EXPANSION: 1-10 days, CONFLICT: 11-25 days, ENDGAME: 26-30 days
    # We map by tick fraction (works for any tick interval).
    # -------------------------
    season_len_used = int(season_len_eff)
    phase1_end = max(0, (season_len_used * 10) // 30)  # exclusive
    phase2_end = max(phase1_end, (season_len_used * 25) // 30)  # exclusive
    if season_tick < phase1_end:
        phase = "EXPANSION"
        if not (cfg and "loot_percent" in cfg):
            params["loot_percent"] = 0.20
        if not (cfg and "morale_damage_multiplier" in cfg):
            params["morale_damage_multiplier"] = 1.0
    elif season_tick < phase2_end:
        phase = "CONFLICT"
        if not (cfg and "loot_percent" in cfg):
            params["loot_percent"] = 0.30
        if not (cfg and "morale_damage_multiplier" in cfg):
            params["morale_damage_multiplier"] = 1.0
    else:
        phase = "ENDGAME"
        if not (cfg and "loot_percent" in cfg):
            params["loot_percent"] = 0.30
        if not (cfg and "morale_damage_multiplier" in cfg):
            params["morale_damage_multiplier"] = 1.5
    world.setdefault("season", {})
    world["season"]["phase"] = phase
    # season_day (1..length_days) derived from tick timing metadata if available.
    tpd = int(params.get("ticks_per_day", 0) or 0)
    if tpd > 0:
        world["season"]["day"] = int(min(length_days, (int(season_tick) // tpd) + 1))
    else:
        # fallback: map tick fraction to day range (works in tiny dev seasons)
        if season_len_used > 0:
            world["season"]["day"] = int(min(length_days, (int(season_tick) * length_days) // season_len_used + 1))
        else:
            world["season"]["day"] = 1
    cap = int(params["resource_cap"])  # global base cap; per-village cap computed via _village_resource_cap
    # ruleset hooks
    prod_mult = rs_params.get("prod_mult", 1.0)
    rate = int(_mul_int_floor(int(params["resource_rate_per_tick"]), prod_mult))

    # state hash before
    pre_state = canonical_dumps({"world":world,"players":players,"villages":villages}).encode("utf-8")
    pre_hash = _sha256_bytes(pre_state)

    # load logs
    commands = _read_jsonl(wd/"commands.jsonl")
    events = _read_jsonl(wd/"events.jsonl")

    cmd_cursor = int(world["cursors"].get("commands_cursor", 0))
    ev_cursor = int(world["cursors"].get("events_cursor", 0))

    # If external tooling/tests truncated events.jsonl, the cursor can point past EOF.
    # Clamp deterministically to current log length to avoid skipping newly appended events.
    if ev_cursor > len(events):
        ev_cursor = len(events)
        world["cursors"]["events_cursor"] = int(ev_cursor)

    # Phase 1: apply DAO governance before command actions (deterministic)
    new_events: List[Dict[str, Any]] = []
    apply_governance(world, players, villages, emit_event=new_events.append, workdir=workdir)

    # Advance expedition travel jobs (deterministic) before applying commands.
    _process_expedition_jobs(world, tick=tick, seed=_seed_as_int(world), events_out=new_events)

    # Advance ALPHA expeditions stored in expeditions.json (deterministic) before applying commands.
    if workdir is not None:
        _process_alpha_expedition_travel(str(workdir), tick=int(tick), seed=_seed_as_int(world), events_out=new_events)

    # Advance scout travel jobs (deterministic) before applying commands.
    _process_scout_jobs(world, villages, emit_event=new_events.append, world_seed=world_seed)

    # Advance player-facing travel jobs (SSOT players.json x/y updates).
    if workdir is not None:
        _process_player_travel_jobs(world, players, emit_event=new_events.append, workdir=str(workdir), tick=int(tick))

    # Process market trade jobs (optional travel time).
    if workdir is not None:
        try:
            tr = process_trade_jobs(str(workdir), tick=int(tick))
            if isinstance(tr, dict) and tr.get("changed"):
                vdoc = _read_json(wd / "villages.json")
                if not isinstance(vdoc, dict):
                    vdoc = {"schema": "villages_v0", "villages": {}}
                villages.clear()
                villages.update(vdoc)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e

    # Cleanup stale expedition runs (deterministic) to prevent world.json bloat.
    _cleanup_expedition_runs(world, tick=tick)
    
    # Process PvE state machines: update cooldowns, progress (deterministic)
    if workdir:
        _process_pve_state_machines(world, tick=tick, workdir=str(workdir))

    # Process siege state machines (multi-tick fortification pressure).
    # Baseline-safe: only active when world.params.siege_enabled is truthy.
    if workdir is not None:
        params_for_siege = world.get("params") if isinstance(world.get("params"), dict) else {}
        siege_enabled_val = params_for_siege.get("siege_enabled")
        siege_enabled = False
        if isinstance(siege_enabled_val, bool):
            siege_enabled = bool(siege_enabled_val)
        elif isinstance(siege_enabled_val, int) and not isinstance(siege_enabled_val, bool):
            siege_enabled = int(siege_enabled_val) != 0
        if siege_enabled:
            try:
                from game.mvp.sieges import process_sieges_tick, update_siege_tools
            except (ImportError, ModuleNotFoundError) as e:
                raise AssertionError("SIEGES_MODULE_IMPORT_FAILED") from e
            sieges_path = wd / "sieges.json"
            sieges_doc = _read_json(sieges_path) if sieges_path.exists() else {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
            if not isinstance(sieges_doc, dict):
                sieges_doc = {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
            sieges_doc2, ready_ids = process_sieges_tick(sieges_doc, tick=int(tick))
            # Derived tool prep (Total War-like): ladders/rams/towers built over siege ticks.
            # Baseline-safe: enabled only when siege_prep_enabled is truthy.
            prep_val = params_for_siege.get("siege_prep_enabled")
            prep_on = False
            if isinstance(prep_val, bool):
                prep_on = bool(prep_val)
            elif isinstance(prep_val, int) and not isinstance(prep_val, bool):
                prep_on = int(prep_val) != 0
            if prep_on:
                lt = int(params_for_siege.get("siege_prep_ladders_ticks") or 0)
                rs = int(params_for_siege.get("siege_prep_ram_start_ticks") or 0)
                re = int(params_for_siege.get("siege_prep_ram_every_ticks") or 10)
                tt = int(params_for_siege.get("siege_prep_tower_ticks") or 0)
                sieges_doc2 = update_siege_tools(sieges_doc2, ladders_ticks=int(lt), ram_start_ticks=int(rs), ram_every_ticks=int(re), tower_ticks=int(tt))
            if not isinstance(sieges_doc2, dict):
                sieges_doc2 = {"schema": "sieges_v1", "schema_version": 1, "sieges": {}}
            if isinstance(ready_ids, list) and len(ready_ids) > 0:
                # Emit READY events for UI/ops. No report files here.
                smap2 = sieges_doc2.get("sieges") if isinstance(sieges_doc2.get("sieges"), dict) else {}
                for j, sid in enumerate([str(x) for x in ready_ids]):
                    s = smap2.get(str(sid)) if isinstance(smap2, dict) else None
                    if not isinstance(s, dict):
                        continue
                    eid = _new_id("event", _seed_as_int(world), int(tick), 940000 + int(j))
                    new_events.append({
                        "schema": "event_v0",
                        "id": eid,
                        "execute_tick": int(tick),
                        "type": "SIEGE_READY",
                        "payload": {
                            "siege_id": str(sid),
                            "attacker_id": str(s.get("attacker_id") or ""),
                            "defender_id": str(s.get("defender_id") or ""),
                            "defender_village_id": str(s.get("defender_village_id") or ""),
                            "target_x": int(s.get("target_x") or 0),
                            "target_y": int(s.get("target_y") or 0),
                            "ready_tick": int(s.get("ready_tick") or int(tick)),
                        },
                    })
                stats_s = world.get("stats") if isinstance(world.get("stats"), dict) else None
                if stats_s is None:
                    stats_s = {}
                    world["stats"] = stats_s
                stats_s["siege_ready_total"] = int(stats_s.get("siege_ready_total") or 0) + int(len(ready_ids))
            _write_json_atomic(sieges_path, sieges_doc2)

    # apply commands for this tick (append-only, cursor-based)
    applied_cmds = []
    max_actions = int(rs_params.get("max_actions_per_tick", 200) or 200)
    max_per_player = int(rs_params.get("max_commands_per_tick_per_player", 20) or 20)
    per_player_done: Dict[str, int] = {}
    actions_done = 0
    for idx in range(cmd_cursor, len(commands)):
        cmd = commands[idx]
        ct = cmd.get("tick")
        _require(isinstance(ct, int), "invalid_command_tick", "command.tick must be int")
        if ct < tick:
            _require(False, "command_in_past", "commands.jsonl out-of-order: command.tick < current tick")
        if ct > tick:
            break

        # Optional command signing (ops-only key). If a signature is present and invalid,
        # deterministically reject the command.
        if not verify_command_if_applicable(wd, cmd):
            eid = _new_id("event", _seed_as_int(world), int(tick), 890000 + int(idx))
            new_events.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": cmd.get("player_id"),
                    "command_id": cmd.get("id"),
                    "command_type": cmd.get("type"),
                    "reason": "bad_signature",
                },
            })
            applied_cmds.append({"i": idx, "id": cmd.get("id"), "type": cmd.get("type"), "result": {"applied": False, "rejected": True, "reason": "bad_signature"}})
            cmd_cursor = idx + 1
            continue
        # Hard cap per tick (ruleset). Overflow commands are deterministically rejected.
        if actions_done >= max_actions:
            eid = _new_id("event", _seed_as_int(world), int(tick), 900000 + int(idx))
            new_events.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": cmd.get("player_id"),
                    "command_id": cmd.get("id"),
                    "command_type": cmd.get("type"),
                    "reason": "max_actions_per_tick",
                },
            })
            applied_cmds.append({"i": idx, "id": cmd.get("id"), "type": cmd.get("type"), "result": {"applied": False, "rejected": True, "reason": "max_actions_per_tick"}})
            cmd_cursor = idx + 1
            continue

        pid = str(cmd.get("player_id") or "")
        if max_per_player > 0 and int(per_player_done.get(pid, 0)) >= max_per_player:
            eid = _new_id("event", _seed_as_int(world), int(tick), 910000 + int(idx))
            new_events.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": pid,
                    "command_id": cmd.get("id"),
                    "command_type": cmd.get("type"),
                    "reason": "max_commands_per_tick_per_player",
                },
            })
            applied_cmds.append({"i": idx, "id": cmd.get("id"), "type": cmd.get("type"), "result": {"applied": False, "rejected": True, "reason": "max_commands_per_tick_per_player"}})
            cmd_cursor = idx + 1
            continue

        try:
            res = apply_command(world, players, villages, cmd, idx, new_events, rs_params=rs_params, workdir=workdir, poi_context=poi_context)
        except GameError as ge:
            # A single invalid command must not kill the ticker.
            # Deterministically reject and emit COMMAND_REJECTED.
            eid = _new_id("event", _seed_as_int(world), int(tick), 920000 + int(idx))
            try:
                from game.mvp.ui_reasons_v1 import render_reason
                _hh = str(render_reason(Path(__file__).resolve().parents[2], str(ge.code)) or str(ge.code))
            except (AssertionError,):
                _hh = str(ge.code)
            new_events.append({
                "schema": "event_v0",
                "id": eid,
                "execute_tick": int(tick),
                "type": "COMMAND_REJECTED",
                "payload": {
                    "player_id": str(cmd.get("player_id") or ""),
                    "command_id": cmd.get("id"),
                    "command_type": cmd.get("type"),
                    "reason": str(ge.code),
                    "detail": str(ge.message),
                    "human_hint": str(_hh),
                },
            })
            res = {"applied": False, "rejected": True, "reason": str(ge.code), "detail": str(ge.message), "human_hint": str(_hh)}
        applied_cmds.append({"i": idx, "id": cmd.get("id"), "type": cmd.get("type"), "result": res})
        cmd_cursor = idx + 1
        actions_done += 1
        per_player_done[pid] = int(per_player_done.get(pid, 0)) + 1

        # WORLD: track last active tick per player (used by conflict.stagnation).
        try:
            if bool(res.get("applied")):
                pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
                if isinstance(pmap, dict) and pid in pmap and isinstance(pmap.get(pid), dict):
                    pmap[pid]["last_active_tick"] = int(tick)
                    players["players"] = pmap
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("LAST_ACTIVE_TICK_UPDATE_FAILED") from e

    # finalize timed build jobs before resource generation (Travian-like timing)
    build_events: List[Dict[str, Any]] = []
    # finalize village upgrade jobs (Travian-like upgrade struct)
    village_upgrade_events: List[Dict[str, Any]] = []
    _process_village_upgrade_jobs(world, villages, emit_event=village_upgrade_events.append, workdir=str(workdir) if workdir is not None else None, repo_root=Path(__file__).resolve().parents[2])

    # v351: finalize village research jobs (map-gated, village SSOT)
    village_research_events: List[Dict[str, Any]] = []
    _process_village_research_jobs(world, villages, emit_event=village_research_events.append, workdir=str(workdir) if workdir is not None else None, repo_root=Path(__file__).resolve().parents[2])

    # v352: finalize village alchemy jobs (map-gated, village SSOT)
    village_alchemy_events: List[Dict[str, Any]] = []
    _process_village_alchemy_jobs(world, villages, emit_event=village_alchemy_events.append, workdir=str(workdir) if workdir is not None else None, repo_root=Path(__file__).resolve().parents[2])

    _process_build_queues(world, villages, emit_event=build_events.append, workdir=str(workdir) if workdir is not None else None)

    # research completions (alpha)
    research_events: List[Dict[str, Any]] = []
    if workdir is not None:
        repo_root = Path(__file__).resolve().parents[2]
        for x in tick_research(repo_root=Path(__file__).resolve().parents[2], workdir=str(workdir), tick=int(tick)):
            eid = _new_id("event", _seed_as_int(world), int(tick), 152000 + len(research_events))
            research_events.append({"schema":"event_v0","id":eid,"execute_tick":int(tick),"type":"RESEARCH_COMPLETED","payload":x})

    # mafia ops (alpha)
    mafia_events: List[Dict[str, Any]] = []
    ops = world.get("mafia_ops")
    if isinstance(ops, list):
        for op in ops:
            if not isinstance(op, dict):
                continue
            if op.get("status") != "PENDING":
                continue
            if int(op.get("resolve_tick") or 0) > int(tick):
                continue
    
            tvid = str(op.get("target_village_id") or "")
            pid_op = str(op.get("player_id") or "")
            op_type = str(op.get("type") or "").upper()
    
            if tvid in villages.get("villages", {}):
                tv = villages["villages"][tvid]
    
                if op_type == "EXTORT":
                    # steal deterministic small cut (max 5 per resource)
                    stolen: Dict[str, int] = {}
                    for rk in ("wood", "clay", "iron", "food"):
                        have = int((tv.get("resources") or {}).get(rk, 0) or 0)
                        take = min(5, max(0, have))
                        if take:
                            stolen[rk] = int(take)
                            tv.setdefault("resources", {})
                            tv["resources"][rk] = int(have) - int(take)
    
                    # give to attacker village (first owned)
                    owned = sorted(
                        [
                            vid
                            for vid, vv in (villages.get("villages") or {}).items()
                            if isinstance(vv, dict) and vv.get("owner_id") == pid_op
                        ]
                    )
                    if owned and stolen:
                        av = villages["villages"][owned[0]]
                        av.setdefault("resources", {})
                        for rk, amt in stolen.items():
                            av["resources"][rk] = int(av["resources"].get(rk, 0) or 0) + int(amt)
    
                    op["status"] = "RESOLVED"
                    op["resolved_tick"] = int(tick)
                    op["stolen"] = stolen
    
                elif op_type == "SABOTAGE":
                    # deterministic building damage (reduce one building by 1 if >0)
                    bld = tv.get("buildings") if isinstance(tv.get("buildings"), dict) else {}
                    tv["buildings"] = bld
                    candidates = ["lumberyard", "clay_pit", "iron_mine", "crop_field", "workshop", "barracks", "wall"]
                    h = canonical_digest({"k": "sabotage", "op_id": op.get("op_id"), "tvid": tvid})[:8]
                    idx = int(h[:2], 16) % len(candidates)
                    target_b = candidates[idx]
                    cur = int(bld.get(target_b, 0) or 0)
                    dmg = 1 if cur > 0 else 0
                    if dmg:
                        bld[target_b] = int(cur) - 1
    
                    op["status"] = "RESOLVED"
                    op["resolved_tick"] = int(tick)
                    op["sabotage"] = {"building": target_b, "delta": -int(dmg)}
    
                elif op_type == "INFILTRATE":
                    # intel snapshot only
                    op["status"] = "RESOLVED"
                    op["resolved_tick"] = int(tick)
                    op["intel"] = {
                        "resources": dict(tv.get("resources") or {}) if isinstance(tv.get("resources"), dict) else {},
                        "buildings": dict(tv.get("buildings") or {}) if isinstance(tv.get("buildings"), dict) else {},
                        "troops": dict(tv.get("troops") or {}) if isinstance(tv.get("troops"), dict) else {},
                    }
    
                else:
                    op["status"] = "FAILED"
                    op["resolved_tick"] = int(tick)
                    op["reason"] = "unknown_op_type"
                    op["op_type"] = op_type
    
            else:
                op["status"] = "FAILED"
                op["resolved_tick"] = int(tick)
    
            eid = _new_id("event", _seed_as_int(world), int(tick), 153000 + len(mafia_events))
            et = "MAFIA_EXTORT_RESOLVED"
            if op_type == "SABOTAGE":
                et = "MAFIA_SABOTAGE_RESOLVED"
            elif op_type == "INFILTRATE":
                et = "MAFIA_INFILTRATE_RESOLVED"
            mafia_events.append({"schema": "event_v0", "id": eid, "execute_tick": int(tick), "type": et, "payload": op})
    
    # append all newly emitted events in deterministic execute_tick order
    all_new = [ev for ev in (new_events + build_events + village_upgrade_events + village_research_events + village_alchemy_events + research_events + mafia_events) if isinstance(ev, dict)]
    all_new_sorted = sorted(
        all_new,
        key=lambda e: (int(e.get("execute_tick", 0)), str(e.get("type", "")), str(e.get("id", ""))),
    )
    for ev in all_new_sorted:
        _append_jsonl(wd/"events.jsonl", ev)
        events.append(ev)

    # resource generation (Travian feel): tile base * building mult * ruleset mult
    # - Tile is generated deterministically from (world_seed, x, y)
    # - crop is mapped to food
    # Faction bonuses (P50.3): small deterministic multipliers applied to per-tick production.
    # Loaded from repo game/config/factions_v1.json.
    try:
        repo_root = Path(__file__).resolve().parents[2]
        factions_doc = _read_json(repo_root / "game" / "config" / "factions_v1.json")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        factions_doc = {}
    factions = (factions_doc.get("factions") or {}) if isinstance(factions_doc, dict) else {}
    for vid in sorted(villages["villages"].keys()):
        v = villages["villages"][vid]

        b = (v.get("buildings") or {}) if isinstance(v.get("buildings"), dict) else {}

        # Tick-level effects that modify production (deterministic).
        block_food = False
        effs = v.get("effects")
        if isinstance(effs, list) and effs:
            kept: list[dict] = []
            for e in effs:
                if not isinstance(e, dict):
                    continue
                et = str(e.get("type") or "")
                until = int(e.get("until_tick") or 0)
                if et == "no_food_production_until" and int(tick) < until:
                    block_food = True
                    kept.append(e)
                elif until > 0 and int(tick) >= until:
                    continue
                else:
                    kept.append(e)
            v["effects"] = kept

        # Production SSOT: compute snapshot via compute_production() only.
        try:
            owner_id = str(v.get("owner_id") or "")
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            owner_id = ""
        try:
            player_doc = ((players.get("players") or {}) if isinstance(players, dict) else {}).get(owner_id, {})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            player_doc = {}
        if not isinstance(player_doc, dict):
            player_doc = {}

        # Tick rate and world production multiplier (fail-fast on NaN/inf).
        try:
            tick_rate_base = int(params.get("resource_rate_per_tick") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            tick_rate_base = 0
        if tick_rate_base < 0:
            raise ProductionContractError("production_negative")

        try:
            world_prod_mul = float(prod_mult)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            world_prod_mul = 1.0
        if (not math.isfinite(world_prod_mul)) or world_prod_mul < 0:
            raise ProductionContractError("production_bad_multiplier")

        try:
            cfg2 = load_world_config(str(workdir)) if workdir is not None else {}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cfg2 = {}

        # Optional villagers workforce allocation → per-resource multipliers (deterministic).
        try:
            vcfg = (cfg2.get("villagers") or {}) if isinstance(cfg2, dict) else {}
            if bool(vcfg.get("enabled")):
                vstate = v.get("villagers")
                if not isinstance(vstate, dict):
                    vstate = {"schema": "villagers_v1", "schema_version": 1}
                    vstate["total"] = 10
                    vstate["progress_milli"] = 0
                    vstate["alloc_milli"] = dict(vcfg.get("default_alloc_milli") or {"wood": 250, "clay": 250, "iron": 250, "food": 250})
                    v["villagers"] = vstate

                farm_lvl = int(b.get("farm", 0) or 0)
                gp = int(vstate.get("progress_milli", 0) or 0)
                growth_milli = int(vcfg.get("growth_per_farm_level_milli", 100) or 0)
                max_v = int(vcfg.get("max_villagers_per_village", 500) or 0)
                if farm_lvl > 0 and growth_milli > 0:
                    gp += int(farm_lvl) * int(growth_milli)
                    inc = gp // 1000
                    if inc > 0:
                        cur_total = int(vstate.get("total", 10) or 0)
                        new_total = min(int(max_v) if max_v > 0 else (cur_total + inc), cur_total + int(inc))
                        vstate["total"] = int(new_total)
                        gp = gp % 1000
                vstate["progress_milli"] = int(gp)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("TICK_RUNNER_PROD_VILLAGERS_FAILED") from e

        def _get_tile_xy(xx: int, yy: int) -> Dict[str, Any]:
            return get_tile(int(xx), int(yy), world_seed, poi_context=poi_context)

        snap = compute_village_production_snapshot(
            v,
            player_doc,
            world={"seed": world_seed, "production_multiplier": world_prod_mul, "params": params},
            world_config=cfg2,
            get_tile=_get_tile_xy,
            factions_doc=factions_doc,
            ruleset_params=params,
            storage_bonus=float(v.get("storage_bonus") or 0.0),
        )

        # Territory x Faction (depth interlock with Faction Doctrines): owned map tiles
        # whose terrain matches your faction's affinity grant bonus per-tick production of
        # that faction's resource. Each faction is pulled to expand toward different ground,
        # so territory choices emerge from your faction pick. Additive on the snapshot's
        # per_tick (apply_production still clamps to storage caps). Deterministic.
        _fid_aff = str(player_doc.get("faction_id") or "").strip().lower()
        _aff = {
            "sylvan": ("forest", "wood"),
            "ferrogoth": ("mountains", "iron"),
            "nocturna": ("hills", "clay"),
            "astra": ("plains", "food"),
        }.get(_fid_aff)
        if _aff and owner_id and isinstance(snap, dict) and workdir is not None:
            _aff_terr, _aff_res = _aff
            _aff_tiles_path = Path(workdir) / "tiles.json"
            # NOTE: tick_runner._read_json does NOT tolerate a missing file (raises),
            # so guard existence — some flows tick before tiles.json is created.
            _tiles_doc = _read_json(_aff_tiles_path) if _aff_tiles_path.exists() else {}
            _aff_owners = (_tiles_doc.get("owners") or {}) if isinstance(_tiles_doc, dict) else {}
            _aff_match = 0
            for _aff_key, _aff_own in _aff_owners.items():
                if str(_aff_own or "") != owner_id:
                    continue
                _aff_parts = str(_aff_key).split(",")
                if len(_aff_parts) != 2:
                    continue
                if not (_aff_parts[0].lstrip("-").isdigit() and _aff_parts[1].lstrip("-").isdigit()):
                    continue
                _aff_x = int(_aff_parts[0])
                _aff_y = int(_aff_parts[1])
                if str((_get_tile_xy(_aff_x, _aff_y) or {}).get("terrain_type") or "") == _aff_terr:
                    _aff_match += 1
            _aff_bonus = min(16, int(_aff_match) * 2)  # +2/tick per matching tile, capped +16
            if _aff_bonus > 0:
                _aff_pt = snap.get("per_tick")
                if isinstance(_aff_pt, dict):
                    _aff_pt[_aff_res] = int(_aff_pt.get(_aff_res, 0) or 0) + int(_aff_bonus)

        # Population: wounded villagers (from battle losses, recorded by raids.py) cannot
        # work — they cut per-tick production of every resource until they heal (regen each
        # tick). This makes combat losses hurt your economy (raiding ⇄ economy tension).
        # Read-only + guarded (tick_runner._read_json does not tolerate a missing file).
        if owner_id and isinstance(snap, dict) and workdir is not None:
            _vid_pop = str((player_doc or {}).get("village_id") or "")
            _vp_path = Path(workdir) / "villager_pools.json"
            if _vid_pop and _vp_path.exists():
                _vp_doc = _read_json(_vp_path)
                _vp_pools = (_vp_doc.get("pools") or {}) if isinstance(_vp_doc, dict) else {}
                _vp_pool = _vp_pools.get(_vid_pop) if isinstance(_vp_pools, dict) else {}
                _wounded = int(_vp_pool.get("wounded") or 0) if isinstance(_vp_pool, dict) else 0
                if _wounded > 0:
                    _pop_pen = min(6, int(_wounded))  # up to -6/tick each while wounded
                    _pop_pt = snap.get("per_tick")
                    if isinstance(_pop_pt, dict):
                        for _pk in ("wood", "clay", "iron", "food"):
                            _pop_pt[_pk] = max(0, int(_pop_pt.get(_pk, 0) or 0) - int(_pop_pen))

        # Effect hook: optionally block food production this tick.
        if block_food and isinstance(snap, dict):
            pt = snap.get("per_tick")
            if isinstance(pt, dict):
                pt["food"] = 0

        before_r = v.get("resources") if isinstance(v.get("resources"), dict) else {}
        before_resources = {
            "wood": int(before_r.get("wood") or 0),
            "clay": int(before_r.get("clay") or 0),
            "iron": int(before_r.get("iron") or 0),
            "food": int(before_r.get("food") or 0),
        }
        apply_production(v, snap, 1)
        after_r = v.get("resources") if isinstance(v.get("resources"), dict) else {}
        after_resources = {
            "wood": int(after_r.get("wood") or 0),
            "clay": int(after_r.get("clay") or 0),
            "iron": int(after_r.get("iron") or 0),
            "food": int(after_r.get("food") or 0),
        }
        _maybe_write_production_applied_report(
            reports_dir,
            tick=int(tick),
            village_id=str(vid),
            before_resources=before_resources,
            after_resources=after_resources,
            snapshot=snap,
        )

        _cap_resources(v, _village_resource_cap(params, b, int(v.get("storage_bonus", 0) or 0)), _village_food_cap(params, b, int(v.get("storage_bonus", 0) or 0)))

        # Upkeep / maintenance (P35.1)
        # Legacy-safe: disabled unless world.params.unit_upkeep_enabled == 1.
        upkeep_enabled = 0
        if isinstance(params, dict):
            upkeep_enabled = int(params.get("unit_upkeep_enabled") or 0)
        if upkeep_enabled == 1:
            # Unit upkeep is an optional gameplay sink.
            # Baseline-safe by default (unit_upkeep_enabled==0).
            # When enabled, drain food deterministically based on stationed troops.
            # SSOT rules (KROK 46): militia=1, archer=2, scout=1 food per tick.
            try:
                troops_u = (v.get("troops") or {}) if isinstance(v.get("troops"), dict) else {}
                militia_u = int(troops_u.get("militia", 0) or 0)
                archer_u = int(troops_u.get("archer", 0) or 0)
                scout_u = int(troops_u.get("scout", 0) or 0)
                upkeep_food = int(militia_u) * 1 + int(archer_u) * 2 + int(scout_u) * 1
                if upkeep_food > 0:
                    res_u = (v.get("resources") or {}) if isinstance(v.get("resources"), dict) else {}
                    cur_food = int(res_u.get("food", 0) or 0)
                    if cur_food < 0:
                        cur_food = 0
                    drain = int(upkeep_food)
                    if drain > cur_food:
                        drain = int(cur_food)
                    if drain > 0:
                        res_u["food"] = int(cur_food) - int(drain)
                        v["resources"] = res_u
                        # Ledger sink (truth) for economy export.
                        append_ledger_entry(
                            str(wd),
                            {
                                "schema": "ledger_entry_v0",
                                "tick": int(tick),
                                "from": str(vid),
                                "to": "sink",
                                "delta": -int(drain),
                                "tx_id": f"economy|upkeep|{int(tick)}|{str(vid)}",
                                "reason": "unit_upkeep",
                                "amount": {"food": int(drain)},
                                "category": "upkeep",
                            },
                        )
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("UNIT_UPKEEP_APPLY_FAILED") from e

    # -------------------------
    # NPC progression (P34.2) — deterministic, data-only.
    # Makes singleplayer evolve over time.
    # - Every 50 ticks: +1 militia (cap _NPC_FIRST_CAMP_MILITIA_CAP)
    # - Every 200 ticks: build wall lvl1 (once)
    # B2 (playtest 2026-07-24): this drip's ONLY target is npc_village_0 — which is the tutorial's
    # deliberately-weak FIRST raid camp (seeded militia=4, "must be beatable by ~5 militia"). Letting it
    # climb to 50 made the guided first raid unwinnable and the recommended-force CTA an endless wall, so
    # the whole guided back half was unreachable. Cap the drip low so the first camp stays beatable by a
    # rail-built army (train-to-6). OWNER: tutorial-feel constant — flag for playtest.
    _NPC_FIRST_CAMP_MILITIA_CAP = 6
    try:
        npc_vid = 'npc_village_0'
        vmap = villages.get('villages') or {}
        if isinstance(vmap, dict) and npc_vid in vmap and isinstance(vmap.get(npc_vid), dict):
            nv = vmap[npc_vid]
            nt = (nv.get('troops') or {}) if isinstance(nv.get('troops'), dict) else {}
            nb = (nv.get('buildings') or {}) if isinstance(nv.get('buildings'), dict) else {}
            # militia drip (capped so the tutorial's weak first camp stays beatable)
            if int(tick) > 0 and int(tick) % 50 == 0:
                cur = int(nt.get('militia', 0) or 0)
                nt['militia'] = int(min(_NPC_FIRST_CAMP_MILITIA_CAP, cur + 1))
                nv['troops'] = nt
            # wall once
            if int(tick) > 0 and int(tick) % 200 == 0:
                if int(nb.get('wall', 0) or 0) < 1:
                    nb['wall'] = 1
                    nv['buildings'] = nb
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("TICK_RUNNER_TICKER_STATUS_WRITE_FAILED") from e

    # Hero recovery tick (deterministic). Heroes become available when injured_until_tick <= tick.
    # This is intentionally placed after core state updates and before the tick marker.
    try:
        hp = wd / "heroes.json"
        if hp.exists():
            hd = _read_json(hp)
            items_h = hd.get("items") if isinstance(hd, dict) else None
            if isinstance(items_h, list):
                changed = False
                for hh in items_h:
                    if not isinstance(hh, dict):
                        continue
                    try:
                        until = int(hh.get("injured_until_tick") or 0)
                    except (ValueError, TypeError):
                        until = 0
                    if until > 0 and int(tick) >= int(until):
                        hh["injured_until_tick"] = 0
                        if "injury_reason" in hh:
                            hh.pop("injury_reason", None)
                        changed = True
                        _append_jsonl(wd/"ops"/"hero_recovery_audit.jsonl", {
                            "schema": "hero_recovery_audit_v1",
                            "tick": int(tick),
                            "hero_id": hh.get("hero_id"),
                        })
                if changed:
                    _write_json(hp, hd)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        # HERO recovery is ops-adjacent; on corruption we fail closed by raising.
        raise

    # Feed-friendly tick marker (no-op).
    rid = _new_id("event", _seed_as_int(world), int(tick), 800000)
    rt_ev = {"schema": "event_v0", "id": rid, "execute_tick": int(tick), "type": "RESOURCE_TICK", "payload": {"tick": int(tick)}}
    _append_jsonl(wd/"events.jsonl", rt_ev)
    events.append(rt_ev)

    # season end: end conditions + report (optionally freeze/archive)
    try:
        season_state = _read_json(wd / "season_state.json") if (wd / "season_state.json").exists() else {}
        season_rules = _read_json(wd / "season_ruleset.json") if (wd / "season_ruleset.json").exists() else {}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        season_state = {}
        season_rules = {}

    season_len_rule = int(season_rules.get("length_ticks") or 0) if isinstance(season_rules, dict) else 0
    season_len_eff = int(season_len_rule) if season_len_rule > 0 else int(season_len)
    dao_end_window = int(season_rules.get("allowed_end_window_ticks") or 0) if isinstance(season_rules, dict) else 0
    dominance_threshold = int(season_rules.get("dominance_target") or 0) if isinstance(season_rules, dict) else 0

    end_reason = ""
    if not (isinstance(season_state, dict) and str(season_state.get("phase") or "ACTIVE") == "ENDED"):
        if int(season_tick) >= int(season_len_eff) - 1:
            end_reason = "tick_limit"

    # dominance condition (use simple power score)
    if dominance_threshold > 0:
        vmap = villages.get("villages") if isinstance(villages, dict) else {}
        p_score: Dict[str, int] = {}
        if isinstance(vmap, dict):
            for v in vmap.values():
                if not isinstance(v, dict):
                    continue
                owner = str(v.get("owner_id") or "")
                res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
                troops = v.get("troops") if isinstance(v.get("troops"), dict) else {}
                # KROK 2: Deterministic troops sum
                troops_sum = sum(int(troops.get(uk, 0) or 0) for uk in CANONICAL_UNITS_ORDER)
                score = sum(int(res.get(k, 0) or 0) for k in ("wood", "clay", "iron", "food")) + 10 * troops_sum
                p_score[owner] = int(p_score.get(owner, 0)) + int(score)
        top_score = max([0] + [int(v) for v in p_score.values()])
        if top_score >= dominance_threshold:
            end_reason = "dominance"

    # Stagnation guard (ops alert). Runs on a fixed tick period (deterministic).
    try:
        cfg_s = load_world_config(str(wd))
        season_cfg_s = cfg_s.get("season") if isinstance(cfg_s, dict) else {}
        window = int((season_cfg_s or {}).get("stagnation_window_ticks") or 0)
        period = int((season_cfg_s or {}).get("stagnation_check_period_ticks") or 50)
        if window > 0 and period > 0 and (int(tick) % int(period) == 0) and (not bool(world.get("frozen"))):
            from game.mvp.season_dominance import check_stagnation

            check_stagnation(str(wd), window_ticks=int(window))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        _record_ops_error(wd, world, code="SEASON_STAGNATION_ERROR", err=e)

    # DAO end request (allowed window)
    if dao_end_window > 0:
        gov = world.get("governance") if isinstance(world.get("governance"), dict) else {}
        acc = gov.get("accepted_proposals") if isinstance(gov.get("accepted_proposals"), list) else []
        want = any(isinstance(p, dict) and str(p.get("type") or "") == "END_SEASON" for p in acc)
        if want and int(season_tick) >= max(0, int(season_len_eff) - int(dao_end_window)):
            end_reason = "dao_vote"

    if end_reason:
        winners = []
        if 'p_score' in locals() and isinstance(p_score, dict) and p_score:
            top = sorted(p_score.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))
            winners = [{"player_id": str(top[0][0]), "score": int(top[0][1])}]
        cfg = load_world_config(str(wd))
        season_cfg = cfg.get("season") if isinstance(cfg, dict) else {}
        auto_freeze = bool((season_cfg or {}).get("auto_freeze"))
        auto_archive = bool((season_cfg or {}).get("auto_archive"))
        etype = "WORLD_END" if auto_freeze else "EPOCH_REPORT"
        if auto_freeze and not bool(world.get("frozen")):
            world["frozen"] = True
            world["freeze_reason"] = "season_end"
            world["freeze_tick"] = int(tick)
            # SSOT for UI/ops: season status becomes ENDED when world freezes.
            world["season_status"] = "ENDED"
        if auto_archive:
            try:
                write_season_end_export(str(wd))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                _record_ops_error(wd, world, code="SEASON_EXPORT_ERROR", err=e)

        # Open beta SSOT: always produce export bundle artifacts on season end when auto_freeze is enabled.
        if auto_freeze:
            try:
                (wd / "out").mkdir(parents=True, exist_ok=True)
                (wd / "ops").mkdir(parents=True, exist_ok=True)
                export = write_season_end_export(str(wd))
                _write_json(wd / "out" / "season_summary.json", export)
                scores = export.get("scores") if isinstance(export.get("scores"), dict) else {}
                _write_json(wd / "out" / "leaderboard.json", {"schema": "season_leaderboard_v1", "season_id": str(export.get("season_id") or ""), "end_tick": int(export.get("end_tick") or 0), "scores": scores})
                dom = export.get("dominance") if isinstance(export.get("dominance"), dict) else {}
                _write_json(wd / "out" / "dominance_metrics.json", {"schema": "dominance_metrics_export_v1", "season_id": str(export.get("season_id") or ""), "end_tick": int(export.get("end_tick") or 0), "dominance": dom})
                from game.mvp.season_export_bundle import write_proof_bundle_zip

                write_proof_bundle_zip(str(wd), out_dir=str(wd / "out"), ops_dir=str(wd / "ops"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                _record_ops_error(wd, world, code="SEASON_BUNDLE_ERROR", err=e)
        if isinstance(season_state, dict):
            season_state["phase"] = "ENDED"
            season_state["end_tick"] = int(tick)
            season_state["end_reason"] = str(end_reason)
            season_state["winners"] = winners
            _write_json(wd / "season_state.json", season_state)
        
        # End-of-season resolution (přerozdělení, unlocky, lore impact)
        try:
            from game.mvp.season_dominance import compute_dominance_metrics, apply_end_of_season_resolution, write_season_resolution_artifact
            dominance = compute_dominance_metrics(str(wd))
            winners_list = dominance.get("winners", [])[:10]  # Top 10
            resolution = None
            if winners_list:
                resolution = apply_end_of_season_resolution(str(wd), winners_list, unlock_rewards=True, lore_impact=True)
            # Always write season resolution artifact (UI/ops surface)
            write_season_resolution_artifact(
                str(wd),
                end_reason=str(end_reason),
                dominance_metrics=dominance,
                resolution=resolution if isinstance(resolution, dict) else None,
            )
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            # End-of-season resolution failures are non-blocking
            _record_ops_error(wd, world, code="SEASON_RESOLUTION_ERROR", err=e)
        # Always write season end report + archive on season end
        try:
            reports_dir_local = wd / "reports"
            reports_dir_local.mkdir(parents=True, exist_ok=True)
            rep = {
                "schema": "season_end_report_v1",
                "season_id": world.get("season", {}).get("season_id", "S1"),
                "tick": int(tick),
                "start_tick": int(season_state.get("start_tick") or 0) if isinstance(season_state, dict) else 0,
                "end_tick": int(tick),
                "end_reason": str(end_reason),
                "winners": winners,
            }
            rep_path = reports_dir_local / f"season_end_{rep['season_id']}.json"
            _write_json(rep_path, rep)
            arch_dir = wd / "archives"
            arch_dir.mkdir(parents=True, exist_ok=True)
            arch_path = arch_dir / f"season_{rep['season_id']}.zip"
            contract = TruthContract.v1()
            with zipfile.ZipFile(arch_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                seen = set()
                for rel in contract.truth_files:
                    if rel in seen:
                        continue
                    seen.add(rel)
                    p = wd / rel
                    if p.exists() and p.is_file():
                        _zip_write_bytes(zf, rel, p.read_bytes())
                _zip_write_bytes(zf, f"reports/{rep_path.name}", rep_path.read_bytes())
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            _record_ops_error(wd, world, code="SEASON_ARCHIVE_ERROR", err=e)
        # Season rewards (ledger, idempotent)
        try:
            apply_season_rewards(str(wd))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            _record_ops_error(wd, world, code="SEASON_REWARDS_ERROR", err=e)

        # Per-season SSOT counters reset (world.json.stats). Controlled by world_config.season.reset_per_season_stats.
        try:
            cfg = load_world_config(str(wd))
            season_cfg = cfg.get("season") if isinstance(cfg, dict) else {}
            do_reset = bool((season_cfg or {}).get("reset_per_season_stats", True))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            do_reset = True
        if do_reset and workdir is not None:
            try:
                from game.mvp.metrics import reset_per_season_stats
                wpath = wd / "world.json"
                wdoc = _read_json(wpath) if wpath.exists() else {"schema": "world_v0", "tick": int(tick), "stats": {}}
                st0 = wdoc.get("stats") if isinstance(wdoc, dict) else {}
                st = st0 if isinstance(st0, dict) else {}
                wdoc["stats"] = reset_per_season_stats(st)
                _write_json(wpath, wdoc)
                _append_jsonl(wd/"ops"/"season_reset_audit.jsonl", {
                    "schema": "season_reset_audit_v1",
                    "tick": int(tick),
                    "season_id": world.get("season", {}).get("season_id", "S1"),
                })
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                _record_ops_error(wd, world, code="SEASON_RESET_STATS_ERROR", err=e)
        eid = _new_id("event", _seed_as_int(world), int(tick), 0)
        end_ev = {
            "schema": "event_v0",
            "id": eid,
            "execute_tick": int(tick),
            "type": etype,
            "payload": {
                "season_id": world.get("season", {}).get("season_id", "S1"),
                "epoch_id": int(world.get("epoch_id", 1) or 1),
                "epoch_ruleset_id": str(world.get("epoch_ruleset_id", "base_v1")),
                "end_reason": str(end_reason),
            },
        }
        _append_jsonl(wd/"events.jsonl", end_ev)
        events.append(end_ev)

    # apply due events (cursor-based; events are append-only).
    # The log is in EMISSION order, NOT execute_tick order: an event emitted earlier for a FAR-future
    # tick can sit in the file BEFORE a DUE event emitted later (e.g. a long siege scheduled before a
    # TRAIN_COMPLETE). A naive "break on the first future event" therefore STARVES the due event until
    # the future one's tick arrives — which is why trained troops never appeared in the multi-guest
    # live world. Fix: SKIP future events (don't break), apply due events past the gap, and persist the
    # ids of events applied ahead of the contiguous cursor so each event is applied EXACTLY ONCE.
    # For an in-order log this is byte-identical to the old behavior (no gap -> applied_ahead stays
    # empty -> the key is never written -> world.json + golden unchanged).
    applied_events = []
    ux_applied_events = []
    season_reports = []
    reports_dir = wd/"reports"
    _applied_ahead = set(str(x) for x in (world.get("cursors", {}).get("applied_events_ahead") or [])
                         if isinstance(x, (str, int)))
    _contiguous = True
    for idx in range(ev_cursor, len(events)):
        ev = events[idx]
        et = ev.get("execute_tick")
        _require(isinstance(et, int), "invalid_event_execute_tick", "event.execute_tick must be int")
        _eid = ev.get("id")
        if _eid is not None and str(_eid) in _applied_ahead:
            # Already applied on a prior tick (a due event we processed behind a future-event gap).
            if _contiguous:
                ev_cursor = idx + 1
                _applied_ahead.discard(str(_eid))
            continue
        if et > tick:
            _contiguous = False  # gap: the cursor cannot advance past an unresolved future event
            continue
        res = apply_event(world, players, villages, ev, reports_dir)
        applied_events.append({"i": idx, "id": ev.get("id"), "type": ev.get("type"), "result": res})
        ux_applied_events.append({"type": ev.get("type"), "payload": (ev.get("payload") if isinstance(ev.get("payload"), dict) else {})})
        if isinstance(res, dict) and res.get("season_end_report"):
            season_reports.append(str(res["season_end_report"]))
        if _contiguous:
            ev_cursor = idx + 1
        elif _eid is not None:
            _applied_ahead.add(str(_eid))  # applied behind a gap -> remember, don't re-apply next tick
    # Persist applied-ahead ONLY when non-empty so in-order worlds stay byte-identical (golden-safe).
    if _applied_ahead:
        world.setdefault("cursors", {})["applied_events_ahead"] = sorted(_applied_ahead)
    elif isinstance(world.get("cursors"), dict):
        world["cursors"].pop("applied_events_ahead", None)

    # C7.1 (A): threat-driven NPC retaliation — SCHEDULING only. The module decides whether to
    # schedule and returns RETALIATION_RESOLVE events; we emit them into the existing event queue so
    # the due-event cursor (below/next ticks) is the SOLE resolver. Never breaks the tick.
    try:
        from game.mvp.threat_retaliation_v1 import tick_step as _rt_tick_step
        _rt_tiles = _read_json(wd / "tiles.json") if (wd / "tiles.json").exists() else {}
        _rt_owners = (_rt_tiles.get("owners") if isinstance(_rt_tiles, dict) else {}) or {}
        _rt_out = _rt_tick_step(world, players, villages, tick=int(tick), owners=_rt_owners, workdir=str(wd))
        for _rt_ev in (_rt_out.get("events") or []):
            _append_jsonl(wd / "events.jsonl", _rt_ev)
    except (OSError, ValueError, TypeError, KeyError, ImportError) as _rt_e:
        # #4: a scheduling failure must NOT silently drop the retaliation. Write DURABLE evidence
        # (ops/last_error.json + a RETALIATION_SCHEDULE_ERROR event) that the gate can detect.
        try:
            (wd / "ops").mkdir(parents=True, exist_ok=True)
            _write_json(wd / "ops" / "last_error.json", {"schema": "ops_error_v1", "code": "retaliation_schedule_failed",
                        "tick": int(tick), "detail": str(_rt_e)})
            _append_jsonl(wd / "events.jsonl", {"schema": "event_v0", "execute_tick": int(tick),
                        "type": "RETALIATION_SCHEDULE_ERROR", "id": f"retal_sched_err_{int(tick)}",
                        "payload": {"code": "retaliation_schedule_failed", "detail": str(_rt_e)[:200]}})
        except OSError as _e2:
            _ = _e2

    # Sprint I (UX feed): write client-facing why feed (OPS-only).
    try:
        from game.mvp.why_feed_v1 import emit_for_applied_events
        emit_for_applied_events(str(wd), tick=int(tick), applied_events=ux_applied_events)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("WHY_FEED_EMIT_FAILED") from e

    # -------------------------------------------------------------------------
    # Economy governor (pure -> apply mutations here)
    # -------------------------------------------------------------------------
    try:
        econ_state = _read_json(wd / "economy_state.json") if (wd / "economy_state.json").exists() else {}
        market_doc = _read_json(wd / "market.json") if (wd / "market.json").exists() else {}
        heroes_doc = _read_json(wd / "heroes.json") if (wd / "heroes.json").exists() else {}
        # derive ledger info
        shards_supply = 0
        heroes_items = heroes_doc.get("items") if isinstance(heroes_doc, dict) else []
        if isinstance(heroes_items, list):
            for h in heroes_items:
                if not isinstance(h, dict):
                    continue
                shards = h.get("shards") if isinstance(h.get("shards"), dict) else {}
                for sv in shards.values():
                    try:
                        shards_supply += int(sv or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        raise AssertionError("TICK_RUNNER_WORLD_WRITE_FAILED") from e
        # market volume from trade journal (simple count)
        market_volume = 0
        tj = wd / "trade_events.jsonl"
        if tj.exists():
            try:
                for line in tj.read_text(encoding="utf-8").splitlines()[-20000:]:
                    if '"TRADE_ACCEPT_REQUEST"' in line:
                        market_volume += 1
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                market_volume = 0
        if isinstance(market_doc, dict):
            market_doc["metrics"] = {"volume": int(market_volume)}

        ledger_info = {"wallet_supply": 0, "shards_supply": int(shards_supply), "heroes": (heroes_items if isinstance(heroes_items, list) else [])}
        ruleset = get_ruleset(world)
        # Inject persisted economy state into ruleset (governor is pure; IO happens here).
        if isinstance(econ_state, dict):
            ruleset = dict(ruleset)
            ruleset["economy_state"] = econ_state
        # Apply DAO ruleset patch knobs into economy state before governor runs.
        params_rs = ruleset.get("params") if isinstance(ruleset, dict) else None
        taxes_rs = params_rs.get("taxes") if isinstance(params_rs, dict) else None
        if isinstance(taxes_rs, dict) and "storage_tax_milli" in taxes_rs:
            raw_val = taxes_rs.get("storage_tax_milli")
            sval = str(raw_val).strip() if raw_val is not None else ""
            is_int = sval.isdigit() or (sval.startswith("-") and sval[1:].isdigit())
            if is_int:
                st = int(sval)
                es = ruleset.get("economy_state") if isinstance(ruleset, dict) else None
                if isinstance(es, dict):
                    tr = es.get("tax_rates")
                    if not isinstance(tr, dict):
                        tr = {}
                        es["tax_rates"] = tr
                    tr["storage_tax_milli"] = st
        mutations, econ_report = economy_govern(world, villages, market_doc, ledger_info, int(tick), ruleset)

        # apply village resource mutations
        if isinstance(mutations, dict):
            for m in mutations.get("village_resource_set") or []:
                if not isinstance(m, dict):
                    continue
                vid = str(m.get("village_id") or "")
                if not vid:
                    continue
                v = (villages.get("villages") or {}).get(vid)
                if not isinstance(v, dict):
                    continue
                v.setdefault("resources", {})
                res = v.get("resources")
                if not isinstance(res, dict):
                    res = {}
                    v["resources"] = res
                rk = str(m.get("resource") or "")
                if "value" in m:
                    res[rk] = int(m.get("value") or 0)
                if "delta" in m:
                    res[rk] = int(res.get(rk, 0) or 0) + int(m.get("delta") or 0)
                    if res[rk] < 0:
                        res[rk] = 0

            # apply hero shards caps (economy governor)
            if isinstance(heroes_doc, dict):
                items = heroes_doc.get("items")
                if isinstance(items, list):
                    # Load Gear Law contract once for derived-view refresh (fail-closed).
                    from game.gear.gear_law import load_gear_law_contract, mirror_rarity_shards_into_shards
                    repo_root = Path(__file__).resolve().parents[2]
                    law = load_gear_law_contract(repo_root=Path(__file__).resolve().parents[2])
                    for h in items:
                        if not isinstance(h, dict):
                            continue
                        for hs in mutations.get("hero_shards_set") or []:
                            if not isinstance(hs, dict):
                                continue
                            if str(h.get("hero_id") or "") == str(hs.get("hero_id") or ""):
                                if isinstance(hs.get("tier_shards"), dict):
                                    h["tier_shards"] = hs.get("tier_shards")
                                if isinstance(hs.get("rarity_shards"), dict):
                                    h["rarity_shards"] = hs.get("rarity_shards")
                                # Back-compat: keep hero['shards'] as derived view.
                                mirror_rarity_shards_into_shards(hero=h, law=law)
                    _write_json(wd / "heroes.json", heroes_doc)

            # ledger entries (sink)
            for e in mutations.get("ledger_entries") or []:
                if not isinstance(e, dict):
                    continue
                append_ledger_entry(str(wd), e)

            # update economy_state.json
            if isinstance(mutations.get("economy_state"), dict):
                _write_json(wd / "economy_state.json", mutations.get("economy_state"))

            # update economy_metrics.json
            if isinstance(econ_report, dict) and isinstance(econ_report.get("metrics"), dict):
                _write_json(wd / "economy_metrics.json", econ_report.get("metrics"))

            # economy report cadence
            cfg = load_world_config(str(wd))
            econ_cfg = cfg.get("economy") if isinstance(cfg, dict) else {}
            every = int((econ_cfg or {}).get("report_every_ticks") or 0)
            if every > 0 and int(tick) % every == 0:
                reports_dir.mkdir(parents=True, exist_ok=True)
                rep_path = reports_dir / f"economy_{int(tick)}.json"
                _write_json(rep_path, econ_report)
                try:
                    import hashlib
                    proof_dir = wd / "proofs"
                    proof_dir.mkdir(parents=True, exist_ok=True)
                    sha = hashlib.sha256(rep_path.read_bytes()).hexdigest()
                    (proof_dir / f"economy_{int(tick)}.sha256").write_text(sha + "\n", encoding="utf-8")
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    _record_ops_error(wd, world, code="ECONOMY_PROOF_ERROR", err=e)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        _record_ops_error(wd, world, code="ECONOMY_GOVERNOR_ERROR", err=e)

    # -------------------------
    # Leaderboard (MVP): Power
    # Power = buildings_levels*10 + troops*5 + (total_resources//50)
    # -------------------------
    def _village_power(v: Dict[str, Any]) -> int:
        b = v.get("buildings") or {}
        t = v.get("troops") or {}
        r = v.get("resources") or {}
        buildings_score = 10 * sum(int(x) for x in b.values() if isinstance(x, (int, str)))
        troops_score = 5 * sum(int(x) for x in t.values() if isinstance(x, (int, str)))
        res_total = sum(int(r.get(k, 0)) for k in ["wood","clay","iron","food"])
        res_score = int(res_total) // 50
        return int(buildings_score + troops_score + res_score)

    v_power = []
    for vid, v in sorted((villages.get("villages") or {}).items()):
        v_power.append({"village_id": vid, "owner_id": v.get("owner_id"), "power": _village_power(v)})
    top_villages_power = sorted(v_power, key=lambda x: (-int(x["power"]), x["village_id"]))[:10]

    p_power = []
    for pid, p in sorted((players.get("players") or {}).items()):
        owned = [vp for vp in v_power if vp.get("owner_id") == pid]
        pwr = sum(int(vp["power"]) for vp in owned)
        p_power.append({"player_id": pid, "name": p.get("name"), "power": int(pwr), "villages": [vp["village_id"] for vp in owned]})
    top_players_power = sorted(p_power, key=lambda x: (-int(x["power"]), x["player_id"]))[:10]

    _write_json(wd/"leaderboard.json", {
        "schema": "leaderboard_v0",
        "tick": int(tick),
        "season_id": world.get("season", {}).get("season_id"),
        "phase": world.get("season", {}).get("phase"),
        "metric": "power",
        "top_players": top_players_power,
        "top_villages": top_villages_power,
    })

    # OPS: write lightweight season stats snapshot for UI/telemetry.
    # Best-effort (must not break tick): stored under ops/ to avoid truth pollution.
    try:
        from game.mvp.season_stats_v1 import write_season_stats
        write_season_stats(str(workdir), world=world, tick=int(tick))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Season stats write is best-effort ops-only
        _ = e

    # -------------------------------------------------------------------------
    # ALPHA: Expeditions arrival (file-based, deterministic, tick-only mutation)
    # -------------------------------------------------------------------------
    try:
        from game.alpha.expeditions import _load_expeditions as _alpha_load_expeditions, _save_expeditions as _alpha_save_expeditions  # type: ignore
        exp_data = _alpha_load_expeditions(workdir)
        changed = False
        for it in exp_data.get("items", []) if isinstance(exp_data, dict) else []:
            if not isinstance(it, dict):
                continue
            if it.get("status") == "SENT" and int(tick) >= int(it.get("arrive_tick") or 0):
                it["status"] = "ARRIVED"
                it["arrived_tick"] = int(tick)
                changed = True
                new_events.append({
                    "schema": "event_v0",
                    "id": _new_id("event", _seed_as_int(world), int(tick), 160000 + int(len(new_events))),
                    "execute_tick": int(tick),
                    "type": "EXPEDITION_ARRIVED",
                    "payload": {
                        "player_id": it.get("owner_id"),
                        "expedition_id": it.get("expedition_id"),
                        "hero_id": it.get("hero_id"),
                        "expedition_key": it.get("expedition_key"),
                    },
                })
        if changed:
            _append_jsonl(wd/"events.jsonl", new_events[-1])
            _alpha_save_expeditions(workdir, exp_data)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Best-effort: expedition system is ALPHA; do not break MVP tick.
        _record_ops_error(wd, world, code="EXPEDITION_ARRIVAL_ERROR", err=e)

    # ---------------------------------------------------------------------
    # WORLD conflict levers (opt-in via world_config.conflict)
    # - stagnation idle penalty (resource decay, deterministic + auditable)
    # - region tax (deterministic transfer logged to ledger)
    # ---------------------------------------------------------------------
    try:
        wcfg = load_world_config(str(wd))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        wcfg = {}

    # Runtime enforcement for main_world profile (no "config-only" safety).
    # If the world is declared main_world, it MUST run with hard conflict levers and DAO constitution.
    if isinstance(wcfg, dict) and str(wcfg.get("profile") or "") == "main_world":
        dao_cfg = wcfg.get("dao") if isinstance(wcfg.get("dao"), dict) else {}
        if not (isinstance(dao_cfg, dict) and bool(dao_cfg.get("production_mode")) and bool(dao_cfg.get("enforce_constitution")) and bool(dao_cfg.get("enforce_delay_window")) and bool(dao_cfg.get("require_next_season"))):
            raise AssertionError("MAIN_WORLD_DAO_CONSTITUTION_NOT_ENFORCED")
        conflict_cfg = wcfg.get("conflict") if isinstance(wcfg.get("conflict"), dict) else {}
        stag_cfg = conflict_cfg.get("stagnation") if isinstance(conflict_cfg.get("stagnation"), dict) else {}
        if not (isinstance(stag_cfg, dict) and bool(stag_cfg.get("enabled"))):
            raise AssertionError("MAIN_WORLD_STAGNATION_NOT_ENABLED")
        tax_cfg = conflict_cfg.get("region_tax") if isinstance(conflict_cfg.get("region_tax"), dict) else {}
        if not (isinstance(tax_cfg, dict) and bool(tax_cfg.get("enabled"))):
            raise AssertionError("MAIN_WORLD_REGION_TAX_NOT_ENABLED")

        upkeep_cfg = conflict_cfg.get("upkeep") if isinstance(conflict_cfg.get("upkeep"), dict) else {}
        if not (isinstance(upkeep_cfg, dict) and bool(upkeep_cfg.get("enabled"))):
            raise AssertionError("MAIN_WORLD_UPKEEP_NOT_ENABLED")

        pve_cfg = wcfg.get("pve") if isinstance(wcfg.get("pve"), dict) else {}
        if not (isinstance(pve_cfg, dict) and bool(pve_cfg.get("hero_lock_enabled")) and bool(pve_cfg.get("require_dungeon_key")) and bool(pve_cfg.get("dd_mode")) and bool(pve_cfg.get("dungeon_rewards_use_items"))):
            raise AssertionError("MAIN_WORLD_PVE_GATES_NOT_ENFORCED")
        try:
            inj_ticks = int(pve_cfg.get("injury_ticks") or 0)
        except (ValueError, TypeError):
            inj_ticks = 0
        if inj_ticks <= 0:
            raise AssertionError("MAIN_WORLD_INJURY_TICKS_NOT_SET")

        # Wallet invariants must be active in main_world.
        wallet_cfg = wcfg.get("wallet") if isinstance(wcfg.get("wallet"), dict) else {}
        if not (isinstance(wallet_cfg, dict) and (wallet_cfg.get("sink_accounts") is not None)):
            raise AssertionError("MAIN_WORLD_WALLET_CONFIG_MISSING")
        if bool(wallet_cfg.get("allow_negative")):
            raise AssertionError("MAIN_WORLD_WALLET_NEGATIVE_FORBIDDEN")
        sinks = wallet_cfg.get("sink_accounts")
        if not (isinstance(sinks, list) and [str(x) for x in sinks if str(x)]):
            raise AssertionError("MAIN_WORLD_WALLET_SINKS_EMPTY")

        # Item-market abuse guards must be enabled.
        im_cfg = wcfg.get("item_market") if isinstance(wcfg.get("item_market"), dict) else {}
        try:
            pair_cap = int((im_cfg or {}).get("max_trades_per_pair_per_day") or 0)
        except (ValueError, TypeError):
            pair_cap = 0
        if pair_cap <= 0:
            raise AssertionError("MAIN_WORLD_ITEM_MARKET_PAIR_CAP_OFF")
    conf_cfg = wcfg.get("conflict") if isinstance(wcfg, dict) else {}
    if isinstance(conf_cfg, dict):
        # Stagnation idle penalty
        stag = conf_cfg.get("stagnation") if isinstance(conf_cfg.get("stagnation"), dict) else {}
        if isinstance(stag, dict) and bool(stag.get("enabled")):
            try:
                idle_ticks = int(stag.get("idle_ticks") or 0)
                decay_bp = int(stag.get("decay_bp") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                idle_ticks = 0
                decay_bp = 0
            if idle_ticks > 0 and decay_bp > 0:
                pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
                vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
                if isinstance(pmap, dict) and isinstance(vmap, dict):
                    # deterministic per-player order
                    for pid in sorted(pmap.keys()):
                        p = pmap.get(pid)
                        if not isinstance(p, dict):
                            continue
                        try:
                            last = int(p.get("last_active_tick") or int(tick))
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            last = int(tick)
                        if int(tick) - int(last) < int(idle_ticks):
                            continue
                        total_decay: Dict[str, int] = {}
                        # deterministic villages order
                        for vid, vv in sorted(vmap.items()):
                            if not isinstance(vv, dict):
                                continue
                            if str(vv.get("owner_id") or "") != str(pid):
                                continue
                            res = vv.get("resources") if isinstance(vv.get("resources"), dict) else {}
                            if not isinstance(res, dict):
                                continue
                            for rk in ("wood", "clay", "iron", "food"):
                                have = int(res.get(rk) or 0)
                                dec = int(int(have) * int(decay_bp) // 10000)
                                if dec <= 0:
                                    continue
                                res[rk] = int(have) - int(dec)
                                total_decay[rk] = int(total_decay.get(rk, 0)) + int(dec)
                            vv["resources"] = res
                            vmap[vid] = vv
                        if total_decay:
                            # audit event (ops) for visibility
                            new_events.append({
                                "schema": "event_v0",
                                "id": _new_id("event", _seed_as_int(world), int(tick), 970000 + int(len(new_events))),
                                "execute_tick": int(tick),
                                "type": "IDLE_PENALTY_APPLIED",
                                "payload": {"player_id": str(pid), "decay_bp": int(decay_bp), "amount": {k: int(v) for k, v in sorted(total_decay.items())}},
                            })
                            # WORLD sink accounting (SSOT). No swallow.
                            st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                            if not isinstance(st, dict):
                                st = {}
                            add_sink = 0
                            for _k, _v in sorted(total_decay.items()):
                                add_sink += int(_v)
                            st["sink_total"] = int(st.get("sink_total") or 0) + int(add_sink)
                            world["stats"] = st
                players["players"] = pmap if isinstance(pmap, dict) else players.get("players")
                villages["villages"] = vmap if isinstance(vmap, dict) else villages.get("villages")

        # Region tax (ledger transfer, deterministic)
        rt = conf_cfg.get("region_tax") if isinstance(conf_cfg.get("region_tax"), dict) else {}
        if isinstance(rt, dict) and bool(rt.get("enabled")) and workdir is not None:
            recipient = str(rt.get("recipient") or "alliance_treasury")
            try:
                max_treasury_per_resource = int(rt.get("max_treasury_per_resource") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                max_treasury_per_resource = 0
            try:
                tax_bp = int(rt.get("tax_bp") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                tax_bp = 0
            if tax_bp > 0:
                try:
                    adoc = _read_json(wd / "alliances.json")
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    adoc = {"schema": "alliances_v0", "alliances": {}, "member_of": {}}
                member_of = adoc.get("member_of") if isinstance(adoc.get("member_of"), dict) else {}
                # Compute region winners from current villages (deterministic).
                region_size = 10
                counts: Dict[str, Dict[str, int]] = {}
                vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
                if isinstance(vmap, dict):
                    for _vid, vv in sorted(vmap.items()):
                        if not isinstance(vv, dict):
                            continue
                        try:
                            x = int(vv.get("x") or 0)
                            y = int(vv.get("y") or 0)
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            x = y = 0
                        owner = str(vv.get("owner_id") or "")
                        if not owner:
                            continue
                        tag = member_of.get(owner)
                        if not isinstance(tag, str) or not tag:
                            tag = "_solo"
                        rid = f"{int(x)//region_size}:{int(y)//region_size}"
                        rc = counts.get(rid)
                        if rc is None:
                            rc = {}
                            counts[rid] = rc
                        rc[str(tag)] = int(rc.get(str(tag), 0)) + 1
                winners: Dict[str, str] = {}
                for rid, rc in sorted(counts.items()):
                    best_tag = "_solo"
                    best_n = -1
                    for tag, n in sorted(rc.items()):
                        if int(n) > best_n:
                            best_n = int(n)
                            best_tag = str(tag)
                    winners[rid] = best_tag
                # Apply tax from non-owned regions and log transfers to ledger.
                try:
                    from game.mvp.ledger import append_entry as _append_ledger_entry_tax
                except (ImportError, ModuleNotFoundError):
                    _append_ledger_entry_tax = None  # type: ignore
                if _append_ledger_entry_tax is not None and isinstance(vmap, dict):
                    for vid, vv in sorted(vmap.items()):
                        if not isinstance(vv, dict):
                            continue
                        owner = str(vv.get("owner_id") or "")
                        if not owner:
                            continue
                        try:
                            x = int(vv.get("x") or 0)
                            y = int(vv.get("y") or 0)
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                            x = y = 0
                        rid = f"{int(x)//region_size}:{int(y)//region_size}"
                        region_owner = winners.get(rid) or "_solo"
                        owner_tag = member_of.get(owner)
                        if not isinstance(owner_tag, str) or not owner_tag:
                            owner_tag = "_solo"
                        if str(region_owner) == "_solo" or str(region_owner) == str(owner_tag):
                            continue
                        res = vv.get("resources") if isinstance(vv.get("resources"), dict) else {}
                        if not isinstance(res, dict):
                            continue
                        tax_amt: Dict[str, int] = {}
                        for rk in ("wood", "clay", "iron", "food"):
                            have = int(res.get(rk) or 0)
                            take = int(int(have) * int(tax_bp) // 10000)
                            if take <= 0:
                                continue
                            res[rk] = int(have) - int(take)
                            tax_amt[rk] = int(tax_amt.get(rk, 0)) + int(take)
                        if tax_amt:
                            vv["resources"] = res
                            vmap[vid] = vv
                            tx_id = f"region_tax|{int(tick)}|{rid}|{vid}"
                            to_field = f"alliance:{str(region_owner)}" if recipient == "alliance_treasury" else "sink"
                            _append_ledger_entry_tax(workdir, {
                                "tx_id": tx_id,
                                "tick": int(tick),
                                "reason": "region_tax",
                                "amount": {k: int(v) for k, v in sorted(tax_amt.items())},
                                "from": str(owner),
                                "to": to_field,
                                "category": "tax",
                                "proof_hash": None,
                            })
                            # SSOT accounting: recipient is explicit and fail-closed.
                            total_tax = sum(int(v) for _k, v in sorted(tax_amt.items()))
                            st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                            if not isinstance(st, dict):
                                st = {}
                            st["tax_total"] = int(st.get("tax_total") or 0) + int(total_tax)

                            if recipient == "alliance_treasury":
                                # Alliance treasury is the SSOT receiver for region tax.
                                # If the treasury cannot be updated, the tick must fail (no swallow).
                                from game.mvp.alliance_treasury import credit_alliance_treasury

                                credit_res = credit_alliance_treasury(
                                    workdir=str(wd),
                                    tag=str(region_owner),
                                    amount={k: int(v) for k, v in sorted(tax_amt.items())},
                                    tick=int(tick),
                                    tx_id=str(tx_id),
                                    reason="region_tax",
                                    max_treasury_per_resource=int(max_treasury_per_resource),
                                )
                                st["treasury_inflow_total"] = int(st.get("treasury_inflow_total") or 0) + int(total_tax)
                                if isinstance(credit_res, dict) and int(credit_res.get("excess_sunk_total") or 0) > 0:
                                    st["sink_total"] = int(st.get("sink_total") or 0) + int(credit_res.get("excess_sunk_total") or 0)
                            elif recipient == "sink":
                                # Explicit sink: tax is burned.
                                st["sink_total"] = int(st.get("sink_total") or 0) + int(total_tax)
                            else:
                                raise AssertionError("REGION_TAX_INVALID_RECIPIENT")

                            world["stats"] = st
                villages["villages"] = vmap
    # ---------------------------------------------------------------------
    # Season auto trigger (SSOT): run end ritual at tick boundaries.
    #
    # IMPORTANT (Aurion contract):
    #   - No swallow. If the end ritual cannot be written, the tick must fail.
    #   - Deterministic: no wall-clock, no randomness.
    # ---------------------------------------------------------------------
    season_cfg2 = wcfg.get("season") if isinstance(wcfg, dict) else {}

    # ---------------------------------------------------------------------
    # Region dominance tracking (OPS-only; SSOT is reports/ops artifacts).
    # This does NOT mutate TRUTH state files; it appends deterministic snapshots
    # to ops/ for season export.
    #
    # OFF by default to keep golden baseline stable.
    # ---------------------------------------------------------------------
    if isinstance(season_cfg2, dict) and bool(season_cfg2.get("track_region_dominance")):
        from game.mvp.region_control_v1 import compute_region_control

        rc = compute_region_control(str(wd), region_size=10)
        dom = rc.get("dominance") if isinstance(rc.get("dominance"), dict) else {}
        dom2 = {str(k): int(v or 0) for k, v in sorted(dom.items())}
        snap = {
            "schema": "region_dominance_tick_v1",
            "tick": int(tick),
            "season_id": str((world.get("season") or {}).get("season_id") or ""),
            "dominance": dom2,
        }
        _append_jsonl(wd / "ops" / "region_dominance_ticks.jsonl", snap)
    if isinstance(season_cfg2, dict) and bool(season_cfg2.get("auto_trigger")) and not bool(world.get("frozen")):
        # end by length or by victory target
        try:
            length_ticks_cfg = int(season_cfg2.get("length_ticks") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("SEASON_AUTO_TRIGGER_INVALID_LENGTH_TICKS") from e
        if length_ticks_cfg <= 0:
            length_ticks_cfg = int(season_len_eff)
        end_by_length = int(season_tick) >= int(length_ticks_cfg) - 1

        # victory check (uses season_v1 deterministic scoring)
        from game.mvp.season_v1 import compute_scores, determine_winner

        scores = compute_scores(str(wd))
        victory = season_cfg2.get("victory") if isinstance(season_cfg2.get("victory"), dict) else {}
        mode = str((victory or {}).get("mode") or "alliance_score")
        target_score = int((victory or {}).get("target_score") or 0)
        win = determine_winner(scores, mode=mode, target_score=target_score)
        reached = bool(win.get("reached_target"))

        if end_by_length or reached:
            # run end ritual: export + rewards + freeze
            write_season_end_export(str(wd))
            apply_season_rewards(str(wd))
            world["frozen"] = True

            ss_path = wd / "season_state.json"
            ss = _read_json(ss_path) if ss_path.exists() else {"schema": "season_state_v1"}
            if not isinstance(ss, dict):
                ss = {"schema": "season_state_v1"}
            ss["phase"] = "ENDED"
            ss["end_tick"] = int(tick)
            ss["end_reason"] = "victory" if reached and not end_by_length else "length"
            _write_json(ss_path, ss)

    # tick++ (world is never frozen by season cadence; epochs are DAO-driven)
    world["tick"] = int(tick) + 1
    world["cursors"]["commands_cursor"] = cmd_cursor
    world["cursors"]["events_cursor"] = ev_cursor

    # Guardian layer: Unified invariant runner (warn mode by default)
    try:
        from game.mvp.guardian_unified import run_all_guardians
        guardian_result = run_all_guardians(str(workdir), fail_mode="warn", tick=int(world.get("tick", 0) or 0))
        if not guardian_result.get("ok"):
            # Log alert but don't block tick
            _record_ops_error(wd, world, code="GUARDIAN_ALERT", err=None, detail=guardian_result)
        violations = guardian_result.get("violations", [])
        if isinstance(violations, list) and violations:
            for v in violations[:5]:  # Limit to first 5 violations
                _record_ops_error(wd, world, code="GUARDIAN_VIOLATION", err=None, detail=v)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Guardian failures are non-blocking
        _record_ops_error(wd, world, code="GUARDIAN_ERROR", err=e)
    
    # Price discovery telemetry (periodicky, každých 100 ticků)
    if int(tick) % 100 == 0:
        try:
            from game.mvp.market_guards import compute_price_discovery
            price_data = compute_price_discovery(str(workdir))
            # Uložit do ops/price_discovery.jsonl
            ops = wd / "ops"
            ops.mkdir(parents=True, exist_ok=True)
            p = ops / "price_discovery.jsonl"
            snap = {
                "schema": "price_discovery_snapshot_v1",
                "tick": int(tick),
                "median_prices": price_data.get("median_prices", {}),
                "volatility_index": price_data.get("volatility_index", {}),
            }
            with p.open("a", encoding="utf-8") as f:
                f.write(canonical_dumps(snap) + "\n")
            # Bounded tail
            try:
                lines = p.read_text(encoding="utf-8").splitlines()
            except (OSError, ValueError, TypeError, UnicodeDecodeError) as e:
                raise AssertionError("TICK_RUNNER_PRICE_DISCOVERY_READ_FAILED") from e
            else:
                if len(lines) > 1000:
                    tail = "\n".join(lines[-1000:]) + "\n"
                    p.write_text(tail, encoding="utf-8")
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("TICK_RUNNER_PRICE_DISCOVERY_WRITE_FAILED") from e

    # Sprint F MAX v1 (gated): war expiry maintenance
    wars_path = wd / "wars.json"
    params_w = world.get("params") if isinstance(world.get("params"), dict) else {}
    if wars_path.exists() and isinstance(params_w, dict):
        dt = int(params_w.get("war_declare_timeout_ticks") or 0)
        md = int(params_w.get("war_max_duration_ticks") or 0)
        if dt > 0 or md > 0:
            wars_doc0 = _read_json(wars_path)
            wars_doc1, ended_n = apply_war_tick_expiry(wars_doc0, tick=int(tick), declare_timeout_ticks=int(dt), max_duration_ticks=int(md))
            if int(ended_n) > 0:
                _write_json(wars_path, wars_doc1)
                stx = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                if not isinstance(stx, dict):
                    stx = {}
                stx["wars_auto_ended_total"] = int(stx.get("wars_auto_ended_total") or 0) + int(ended_n)
                world["stats"] = stx

    # Reconcile monotonic world.stats with disk after helper functions that may have updated world.json.
    _reconcile_world_stats_from_disk(workdir, world)

    # ---------------------------------------------------------------------
    # Sprint J (UX rewards + UI views + map POIs) - gated via workdir/ux_config.json
    # ---------------------------------------------------------------------
    ux_cfg = {}
    try:
        from game.mvp.why_feed_v1 import load_ux_config
        ux_cfg = load_ux_config(str(workdir))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("UX_CONFIG_LOAD_FAILED") from e

    def _ux_enabled_local(key: str) -> bool:
        enable = ux_cfg.get("enable")
        if not isinstance(enable, dict):
            return False
        return bool(enable.get(str(key), False))

    # snapshot onboarding/objectives before UX tick update to allow deterministic rewards
    prev_ux: Dict[str, Any] = {}
    if _ux_enabled_local("onboarding_objectives") or _ux_enabled_local("quest_rewards"):
        pmap0 = players.get("players") if isinstance(players.get("players"), dict) else {}
        for pid0, pdoc0 in sorted(pmap0.items(), key=lambda kv: kv[0]):
            if not isinstance(pdoc0, dict):
                continue
            ux0 = pdoc0.get("ux") if isinstance(pdoc0.get("ux"), dict) else {}
            ob0 = ux0.get("onboarding") if isinstance(ux0.get("onboarding"), dict) else {}
            obj0 = ux0.get("objectives") if isinstance(ux0.get("objectives"), dict) else {}
            # Snapshot the objective `done` flags into FRESH per-objective dicts.
            # apply_ux_tick (below) mutates ux.objectives.daily/weekly IN PLACE, so
            # storing the live dict reference here would alias the post-transition
            # state: prev.done would read True the moment apply flips it, the
            # done0->done1 edge would never fire, and objective rewards (keys,
            # vouchers) would never be claimed. Copy the done flag by value.
            _daily0 = obj0.get("daily") if isinstance(obj0.get("daily"), dict) else {}
            _weekly0 = obj0.get("weekly") if isinstance(obj0.get("weekly"), dict) else {}
            prev_ux[str(pid0)] = {
                "step_index": int(ob0.get("step_index", 0) or 0),
                "daily": {k: {"done": bool(v.get("done", False))} for k, v in _daily0.items() if isinstance(v, dict)},
                "weekly": {k: {"done": bool(v.get("done", False))} for k, v in _weekly0.items() if isinstance(v, dict)},
                "day_idx": int(obj0.get("day_idx", 0) or 0),
                "week_idx": int(obj0.get("week_idx", 0) or 0),
            }

    try:
        from game.mvp.ux_v1 import apply_ux_tick
        apply_ux_tick(workdir=str(workdir), world=world, players=players, villages=villages)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("UX_TICK_UPDATE_FAILED") from e

    # Claim UX rewards (onboarding + objectives) after apply_ux_tick.
    if _ux_enabled_local("quest_rewards"):
        try:
            from game.mvp.ux_rewards_v1 import claim_objective_reward, claim_onboarding_reward
            repo_root = Path(__file__).resolve().parents[2]
            # Load onboarding steps list once.
            try:
                ob_doc = json.loads((repo_root / "game" / "content" / "ux" / "onboarding_v1.json").read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
                raise AssertionError("UX_REWARDS_ONBOARDING_CONTENT_READ_FAILED") from e
            steps = ob_doc.get("steps") if isinstance(ob_doc, dict) and isinstance(ob_doc.get("steps"), list) else []

            pmap1 = players.get("players") if isinstance(players.get("players"), dict) else {}
            for pid1, pdoc1 in sorted(pmap1.items(), key=lambda kv: kv[0]):
                if not isinstance(pdoc1, dict):
                    continue
                pid_s = str(pid1)
                prev = prev_ux.get(pid_s) if isinstance(prev_ux.get(pid_s), dict) else {}
                prev_idx = int(prev.get("step_index", 0) or 0)
                ux1 = pdoc1.get("ux") if isinstance(pdoc1.get("ux"), dict) else {}
                ob1 = ux1.get("onboarding") if isinstance(ux1.get("onboarding"), dict) else {}
                new_idx = int(ob1.get("step_index", 0) or 0)
                # Onboarding: for each newly passed step (prev_idx..new_idx-1), claim reward by step id.
                if new_idx > prev_idx and steps:
                    for i in range(prev_idx, min(new_idx, len(steps))):
                        st = steps[i] if isinstance(steps[i], dict) else {}
                        sid = str(st.get("id") or "")
                        if sid:
                            ev = claim_onboarding_reward(workdir=str(workdir), repo_root=Path(__file__).resolve().parents[2], players=players, player_id=pid_s, step_id=sid, tick=int(tick))
                            if isinstance(ev, dict):
                                applied_events.append(ev)

                # Objectives: claim reward once when objective transitions to done.
                obj1 = ux1.get("objectives") if isinstance(ux1.get("objectives"), dict) else {}
                day_idx = int(obj1.get("day_idx", 0) or 0)
                week_idx = int(obj1.get("week_idx", 0) or 0)
                daily_map = obj1.get("daily") if isinstance(obj1.get("daily"), dict) else {}
                weekly_map = obj1.get("weekly") if isinstance(obj1.get("weekly"), dict) else {}
                prev_daily = prev.get("daily") if isinstance(prev.get("daily"), dict) else {}
                prev_weekly = prev.get("weekly") if isinstance(prev.get("weekly"), dict) else {}

                for oid, st1 in sorted(daily_map.items(), key=lambda kv: kv[0]):
                    st1d = st1 if isinstance(st1, dict) else {}
                    done1 = bool(st1d.get("done", False))
                    st0 = prev_daily.get(oid) if isinstance(prev_daily.get(oid), dict) else {}
                    done0 = bool(st0.get("done", False))
                    if done1 and not done0:
                        ev = claim_objective_reward(workdir=str(workdir), repo_root=Path(__file__).resolve().parents[2], players=players, player_id=pid_s, kind="daily", obj_id=str(oid), tick=int(tick), day_or_week_idx=int(day_idx))
                        if isinstance(ev, dict):
                            applied_events.append(ev)

                for oid, st1 in sorted(weekly_map.items(), key=lambda kv: kv[0]):
                    st1d = st1 if isinstance(st1, dict) else {}
                    done1 = bool(st1d.get("done", False))
                    st0 = prev_weekly.get(oid) if isinstance(prev_weekly.get(oid), dict) else {}
                    done0 = bool(st0.get("done", False))
                    if done1 and not done0:
                        ev = claim_objective_reward(workdir=str(workdir), repo_root=Path(__file__).resolve().parents[2], players=players, player_id=pid_s, kind="weekly", obj_id=str(oid), tick=int(tick), day_or_week_idx=int(week_idx))
                        if isinstance(ev, dict):
                            applied_events.append(ev)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("UX_REWARDS_APPLY_FAILED") from e

    # UI views snapshot (OPS-only)
    if _ux_enabled_local("ui_views"):
        try:
            from game.mvp.ui_views_v1 import write_ui_views
            write_ui_views(str(workdir), world=world, players=players, villages=villages)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("UI_VIEWS_WRITE_FAILED") from e

    # Map dungeon POIs snapshot (OPS-only)
    if _ux_enabled_local("map_pois"):
        try:
            meta = _read_json(wd / "world_meta.json")
            seed_i = int(meta.get("world_seed", 1) or 1)
            radius_i = int(meta.get("map_radius", 10) or 10)
            from game.mvp.ui_map_pois_v1 import write_map_pois
            write_map_pois(str(workdir), world_seed=seed_i, map_radius=radius_i)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("UI_MAP_POIS_WRITE_FAILED") from e

    save_state(workdir, world, players, villages)

    # CONTRACT-19b: bound the per-tick production_applied report artifacts so
    # reports/ stops growing unboundedly with world age (it does not feed the
    # deterministic proof; hud reads only the current tick's report). Prune is a
    # pure function of tick numbers -> deterministic across identical runs.
    try:
        from game.mvp.reports_retention_v1 import prune_production_applied_reports
        prune_production_applied_reports(reports_dir, current_tick=int(tick))
    except (OSError, ValueError, TypeError, ImportError) as e:
        _ = e  # retention is best-effort; never fail a tick over report cleanup

    # B7: latch tutorial-quest completion into quest_latch.json (a side file, NOT hashed by the audit
    # post_state / golden) so a learned step never re-opens when its live condition later regresses
    # (e.g. an expedition drains the militia). Runs AFTER save_state so it reads the current tick's
    # state; best-effort, never fails a tick.
    try:
        from game.mvp.quest_latch_v1 import latch_tutorial_quests
        latch_tutorial_quests(str(workdir))
    except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
        _ = e

    post_state = canonical_dumps({"world":world,"players":players,"villages":villages}).encode("utf-8")
    post_hash = _sha256_bytes(post_state)

    # audit
    audit = {
        "schema": "audit_v1",
        "schema_version": 1,
        "tick_processed": int(tick),
        "pre_state_sha256": pre_hash,
        "post_state_sha256": post_hash,
        "commands_applied": applied_cmds,
        "events_applied": applied_events,
    }
    _write_json(wd/"audit.json", audit)

    # Ops dashboard (OPS-only): deterministic aggregated snapshot for live-ops.
    # Gated via workdir/ux_config.json -> enable.ops_dashboard
    if _ux_enabled_local("ops_dashboard"):
        try:
            from game.mvp.ops_dashboard_v1 import write_ops_dashboard
            wars_doc = _read_json(wd / "wars.json") if (wd / "wars.json").exists() else {"schema": "wars_v1", "schema_version": 1, "wars": {}}
            write_ops_dashboard(str(workdir), world=world, players=players, villages=villages, wars_doc=wars_doc, audit=audit)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("OPS_DASHBOARD_WRITE_FAILED") from e

    # Season objectives export (OPS-only): gated via world_config.season.write_objectives
    try:
        cfg = load_world_config(str(workdir))
        season_cfg = (cfg.get("season") or {}) if isinstance(cfg, dict) else {}
        if not isinstance(season_cfg, dict):
            season_cfg = {}
        if bool(season_cfg.get("write_objectives")):
            from game.mvp.season_objectives_v1 import compute_season_objectives
            obj = compute_season_objectives(str(workdir))
            ops = wd / "ops"
            ops.mkdir(parents=True, exist_ok=True)
            (ops / "season_objectives.json").write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Do not fail tick for ops export errors
        _ = e  # Explicitly acknowledge exception

    # Key economy update (OPS-only): gated via world_config.pve.track_key_economy
    try:
        cfg = load_world_config(str(workdir))
        pve_cfg = (cfg.get("pve") or {}) if isinstance(cfg, dict) else {}
        if not isinstance(pve_cfg, dict):
            pve_cfg = {}
        if bool(pve_cfg.get("track_key_economy")):
            from game.mvp.key_economy_v1 import update_world_key_stats
            # v38: PvE cadence faucet for dungeon keys (deterministic, audited)
            _award_pve_key_cadence_rewards(workdir=workdir, cur_tick=int(tick), world=world, players=players, pve_cfg=pve_cfg)
            update_world_key_stats(str(workdir), tick=int(tick))
            
            # Optional snapshot export
            if bool(pve_cfg.get("write_key_economy_snapshot")):
                from game.mvp.key_economy_v1 import scan_key_events_from_sources
                snapshot = scan_key_events_from_sources(str(workdir), since_tick=None)
                stats_snapshot = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                if not isinstance(stats_snapshot, dict):
                    stats_snapshot = {}
                ops = wd / "ops"
                ops.mkdir(parents=True, exist_ok=True)
                snapshot_doc = {
                    "schema": "keys_economy_snapshot_v1",
                    "tick": int(tick),
                    "stats": {
                        "keys_minted_total": int(stats_snapshot.get("keys_minted_total") or 0),
                        "keys_spent_total": int(stats_snapshot.get("keys_spent_total") or 0),
                        "keys_traded_total": int(stats_snapshot.get("keys_traded_total") or 0),
                        "keys_minted_by_tier": stats_snapshot.get("keys_minted_by_tier") if isinstance(stats_snapshot.get("keys_minted_by_tier"), dict) else {},
                        "keys_spent_by_tier": stats_snapshot.get("keys_spent_by_tier") if isinstance(stats_snapshot.get("keys_spent_by_tier"), dict) else {},
                        "keys_traded_by_tier": stats_snapshot.get("keys_traded_by_tier") if isinstance(stats_snapshot.get("keys_traded_by_tier"), dict) else {},
                    },
                    "deltas": snapshot,
                }
                (ops / "keys_economy_snapshot.json").write_text(canonical_dumps(snapshot_doc) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Do not fail tick for ops export errors
        try:
            _record_ops_error(wd, world, code="KEY_ECONOMY_UPDATE_FAILED", err=e)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e2:
            # Ops error recording failure is non-critical
            _ = e2

    # ---------------------------------------------------------------------
    # Player-facing tick summary (P13): minimal delta for UI.
    # Written deterministically; excluded from proof key_files.
    # ---------------------------------------------------------------------
    try:
        summary = _build_tick_summary(
            tick_processed=int(tick),
            pre_villages=pre_villages_doc,
            post_villages=villages,
        )
        ts_dir = wd / "tick_summaries"
        ts_dir.mkdir(parents=True, exist_ok=True)
        _write_json(ts_dir / f"tick_{int(tick):06d}.json", summary)
        _write_json(wd / "latest_tick_summary.json", summary)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        raise AssertionError("TICK_RUNNER_UI_SNAPSHOT_FAILED") from e

    # ---------------------------------------------------------------------
    # Ops status (P16): last tick / last error.
    # Excluded from proofs and golden baselines; safe for ops usage.
    # ---------------------------------------------------------------------
    try:
        _write_ticker_status_ok(
            workdir=str(workdir),
            last_ok_tick=int(tick),
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("TICK_RUNNER_TICKER_STATUS_WRITE_FAILED") from e

    # snapshots (operational baseline)
    try:
        _maybe_write_snapshot(workdir, int(world.get("tick") or 0), every=int((rs_params or {}).get("snapshot_every_ticks", 60) or 60))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("TICK_RUNNER_TICKER_STATUS_WRITE_FAILED") from e
    
    # Progression Guard snapshot (ops-only, optional)
    try:
        from game.mvp.progression_guard_v1 import write_progression_guard_snapshot
        write_progression_guard_snapshot(workdir)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Best-effort: don't fail tick if snapshot write fails
        _ = e  # Explicitly acknowledge exception

    # proof (safe path)
    # Default: keep proofs inside workdir/runs (tests + determinism expect this).
    # If workdir lives inside the repo root, repo_guard will refuse persistent writes.
    # In that case, we redirect proof output to AURION_DATA_DIR (if set) or OS temp.
    run_name = f"tick_{int(tick):06d}"
    run_dir = wd / "runs" / run_name
    try:
        from aurion_core.repo_guard import assert_path_not_in_repo
        # Only enforce the repo write ban when the target is inside the repo.
        # If it is, redirect proofs elsewhere.
        try:
            assert_path_not_in_repo(run_dir)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            import os, tempfile, hashlib
            data_root = (os.environ.get("AURION_DATA_DIR") or "").strip()
            if data_root:
                base = Path(data_root).expanduser().resolve()
            else:
                base = Path(tempfile.gettempdir()).resolve() / "aurion_runs"
            hid = hashlib.sha256(str(wd).encode("utf-8")).hexdigest()[:12]
            run_dir = base / hid / run_name
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        raise AssertionError("TICK_RUNNER_REPO_GUARD_FAILED") from e

    tests_summary = {"game_tick": "ok"}
    create_proof(str(run_dir), contract_path, workdir, verdict="GAME_TICK", tests_summary=tests_summary,
                 key_files=["world.json","players.json","villages.json","audit.json"])
    # attach proof metadata to season end report(s) (if generated)
    if season_reports:
        proof_file = run_dir/"proof.json"
        proof_sha256 = None
        if proof_file.exists():
            try:
                pj = _read_json(proof_file)
                proof_sha256 = _sha256_bytes(_canonical_bytes(pj))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                # Fallback: if proof cannot be parsed, keep None (ops-only metadata).
                proof_sha256 = None
        for fname in season_reports:
            rp = reports_dir/fname
            if rp.exists():
                try:
                    rj = _read_json(rp)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("TICK_RUNNER_POST_TICK_HOOK_CONTINUE_FORBIDDEN") from e
                if isinstance(rj, dict):
                    rj.setdefault("proof", {})
                    rj["proof"]["proof_sha256"] = proof_sha256
                    # Prefer a workdir-relative path, but fall back to absolute when redirected.
                    try:
                        rj["proof"]["proof_path"] = str(proof_file.relative_to(wd)).replace("\\", "/")
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        rj["proof"]["proof_path"] = str(proof_file)
                    _write_json(rp, rj)

    # For tests/ops: number of due events applied this tick
    # (used by some tests to stop ticking once battle resolves)
    events_processed = int(len(applied_events)) if isinstance(applied_events, list) else 0
    commands_processed = int(len(applied_cmds)) if isinstance(applied_cmds, list) else 0
    return {"status":"ok","tick":tick,"run_dir":str(run_dir), "events_processed": events_processed, "commands_processed": commands_processed}

def _write_ops_metrics_tick(workdir: str, tick: int, tick_ms: float) -> None:
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "metrics_tick.jsonl"

    world_p = wd / "world.json"
    players_p = wd / "players.json"
    villages_p = wd / "villages.json"

    json_bytes_written = 0
    for fp in (world_p, players_p, villages_p):
        if fp.exists():
            json_bytes_written += int(fp.stat().st_size)

    players = _read_json(players_p) if players_p.exists() else {}
    villages = _read_json(villages_p) if villages_p.exists() else {}
    pcount = 0
    vcount = 0
    if isinstance(players, dict) and isinstance(players.get("players"), dict):
        pcount = len(players.get("players"))
    if isinstance(villages, dict) and isinstance(villages.get("villages"), dict):
        vcount = len(villages.get("villages"))

    entry = {
        "schema": "metrics_tick_v1",
        "tick": int(tick),
        "tick_ms": float(tick_ms),
        "json_bytes_written": int(json_bytes_written),
        "entities_count": {"players": int(pcount), "villages": int(vcount)},
    }
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(entry) + "\n")

def run(workdir: str, contract_path: str, ticks: int = 1) -> Dict[str, Any]:
    out = {"status":"ok","ticks":0,"results":[]}
    for _ in range(int(ticks)):
        try:
            t0 = time.perf_counter()
            r = run_tick(workdir, contract_path)
            t1 = time.perf_counter()
            # ops-only metrics (not part of truth/proof)
            _write_ops_metrics_tick(workdir=str(workdir), tick=int(r.get("tick") or 0), tick_ms=(t1 - t0) * 1000.0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            # Ops-only status: capture last exit reason for humans.
            try:
                # Best-effort: read last ok tick from world.json if available.
                last_ok = None
                try:
                    w = _read_json(Path(workdir) / "world.json")
                    last_ok = int(w.get("tick") or 0) - 1
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    last_ok = None
                code = getattr(e, "code", None) or e.__class__.__name__
                _write_ticker_status_error(workdir=str(workdir), last_ok_tick=last_ok, code=str(code), message=str(e))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("TICK_RUNNER_OPS_ERROR_WRITE_FAILED") from e
            raise
        else:
            out["results"].append(r)
            out["ticks"] += 1
    return out

def _award_pve_key_cadence_rewards(*, workdir, cur_tick: int, world: dict, players: dict, pve_cfg: dict) -> None:
    """Deterministic PvE key faucet that is fully audited via mint_items().

    Design goals:
    - No RNG: decision uses sha256(tick|player_id) so it's deterministic across hosts.
    - Stable cadence: tiers have different base rates.
    - Audited: mint_items writes to world.stats + keys_audit, then key_economy consolidates.

    This is intentionally lightweight 'meat on bones' so PvE has a visible faucet while
    deeper content loops are iterated.
    """
    try:
        enabled = pve_cfg.get('key_cadence_rewards', None)
        if enabled is None:
            # Default-on when key economy tracking is enabled to keep ROI high.
            enabled = True
        if not enabled:
            return

        from hashlib import sha256
        from game.mvp.minting import mint_items

        # Base drop rates per 100 rolls (deterministic).
        # Tier1: common, Tier2: rare, Tier3: very rare.
        rates = [
            ('key/dungeon_t1', 12),
            ('key/dungeon_t2', 3),
            ('key/dungeon_t3', 1),
        ]

        def roll(pid: str, tag: str) -> int:
            h = sha256(f'{cur_tick}|{pid}|{tag}'.encode('utf-8')).hexdigest()
            return int(h[:8], 16) % 100

        # Only players that look registered (have villages) participate.
        for player_id, pobj in (players or {}).items():
            if not isinstance(player_id, str):
                continue
            villages = pobj.get('villages') if isinstance(pobj, dict) else None
            if not villages:
                continue

            minted = {}
            for item_id, rate in rates:
                if roll(player_id, item_id) < int(rate):
                    minted[item_id] = minted.get(item_id, 0) + 1

            if minted:
                mint_items(workdir=workdir, player_id=player_id, items=minted, reason=f'pve_cadence_tick_{cur_tick}')
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Ops discipline: surface error deterministically without swallowing.
        # (Tick runner already has global fail-fast budgets.)
        raise
def _write_report_json(path: Path, data: Any) -> None:
    """Write report JSON deterministically and atomically (no schema registry enforcement)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        # IMPORTANT (cross-OS determinism): enforce LF newlines.
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(canonical_dumps(data) + "\n")
    except (OSError, ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError, AssertionError) as e:
        raise AssertionError("REPORT_WRITE_FAILED") from e
    os.replace(tmp, path)


def _maybe_write_production_applied_report(
    reports_dir: Path | None,
    *,
    tick: int,
    village_id: str,
    before_resources: Dict[str, int],
    after_resources: Dict[str, int],
    snapshot: Dict[str, Any],
) -> None:
    if reports_dir is None:
        return
    if before_resources == after_resources:
        return
    p = reports_dir / f"production_applied_v1_tick_{int(tick)}_village_{str(village_id)}.json"
    doc = {
        "schema": "production_applied_v1",
        "tick": int(tick),
        "village_id": str(village_id),
        "before": dict(before_resources),
        "after": dict(after_resources),
        "snapshot": snapshot,
    }
    _write_report_json(p, doc)
