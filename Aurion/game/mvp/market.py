from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps

from game.mvp.activity import append_event
from game.mvp.ledger import append_entry as append_ledger_entry
from game.mvp.world_config import load_world_config


RESOURCE_KEYS = ("wood", "clay", "iron", "food")
# KROK 96: Keys are tradeable resources
KEY_ITEM_KEYS = ("dungeon_key_tier_2", "dungeon_key_tier_3")
LOCK_TTL_TICKS = 30  # stale LOCKED offers may be released/reconciled after this many ticks


def _market_disabled_path(workdir: str) -> Path:
    return Path(workdir) / "market_disabled.json"


def _write_market_disabled(workdir: str, *, code: str, detail: str) -> None:
    p = _market_disabled_path(workdir)
    tick = _get_tick(workdir)
    obj = {
        "schema": "market_disabled_v0",
        "tick": int(tick),
        "code": str(code),
        "detail": str(detail),
    }
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, p)


def _fail_closed_journal(workdir: str) -> bool:
    cfg = load_world_config(workdir)
    if not isinstance(cfg, dict):
        return False
    mk = cfg.get("market")
    if not isinstance(mk, dict):
        return False
    return bool(mk.get("fail_closed_journal") is True)


def _assert_market_not_disabled(workdir: str) -> None:
    p = _market_disabled_path(workdir)
    if not p.exists():
        return
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError, TypeError):
        raise MarketError("market_disabled", "market_disabled.json corrupt")
    if not isinstance(obj, dict):
        raise MarketError("market_disabled", "market_disabled.json invalid")
    raise MarketError("market_disabled", f'{obj.get("code")}:{obj.get("detail")}')


def _assert_player_has_marketplace(workdir: str, player_id: str) -> None:
    """Per-player trade gate (Village Depth Wave 1, 2026-07-12): a village
    needs a built Marketplace (level >= 1) to CREATE or ACCEPT trades.
    Separate from _assert_market_not_disabled (a world-wide ops kill-switch)
    -- this is a player-progression gate, not an emergency disable."""
    vid = _find_village_id_for_player(workdir, player_id)
    if not vid:
        raise MarketError("missing_village")
    vdoc = _read_json(_villages_path(workdir), {"schema": "villages_v0", "villages": {}})
    vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    vrec = vmap.get(vid) if isinstance(vmap, dict) else None
    lvl = int((vrec or {}).get("buildings", {}).get("market", 0) or 0) if isinstance(vrec, dict) else 0
    if lvl < 1:
        raise MarketError("market_building_required", "Build a Marketplace to trade")


def _lock_ttl_ticks(workdir: str) -> int:
    try:
        cfg = load_world_config(workdir)
        mk = (cfg.get("market") or {}) if isinstance(cfg, dict) else {}
        v = int((mk.get("lock_ttl_ticks") or 0) if isinstance(mk, dict) else 0)
        return max(1, v) if v > 0 else int(LOCK_TTL_TICKS)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return int(LOCK_TTL_TICKS)

def _offer_ttl_ticks(workdir: str) -> int:
    try:
        cfg = load_world_config(workdir)
        mk = (cfg.get("market") or {}) if isinstance(cfg, dict) else {}
        v = int((mk.get("offer_ttl_ticks") or 0) if isinstance(mk, dict) else 0)
        return max(0, v)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0

def _load_economy_state(workdir: str) -> Dict[str, Any]:
    p = Path(workdir) / "economy_state.json"
    obj = _read_json(p, {})
    return obj if isinstance(obj, dict) else {}

def _market_e_enabled(workdir: str) -> bool:
    """Return True if Sprint E behavior changes are enabled.

    Default: False (baseline-safe).
    SSOT: world.json.params.market_e_enabled
    """
    try:
        wdoc = _read_json(Path(workdir) / "world.json", {})
        params = wdoc.get("params") if isinstance(wdoc, dict) else None
        if not isinstance(params, dict):
            return False
        v = params.get("market_e_enabled")
        if isinstance(v, bool):
            return bool(v)
        if isinstance(v, int) and not isinstance(v, bool):
            return int(v) == 1
        return False
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return False

def _ux_enabled_for_objectives(workdir: str) -> bool:
    """Return True if UX onboarding/objectives are enabled for this workdir.

    Gate is workdir-local (ux_config.json) to keep baseline stable by default.
    """
    try:
        from game.mvp.ux_v1 import ux_enabled
        return bool(ux_enabled(str(workdir)))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
        return False



def _market_region_size(workdir: str) -> int:
    """Region size for market settlement logic.

    SSOT: world_config.market.region_size (default 10)
    """
    cfg = load_world_config(workdir)
    mk = (cfg.get("market") or {}) if isinstance(cfg, dict) else {}
    try:
        rs = int((mk.get("region_size") or 10) if isinstance(mk, dict) else 10)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        rs = 10
    return max(1, int(rs))


def _region_id_for_xy(*, x: int, y: int, region_size: int) -> str:
    rx = int(x) // int(region_size)
    ry = int(y) // int(region_size)
    return f"r_{rx}_{ry}"


def _region_id_for_village(vdoc: Dict[str, Any], *, village_id: str, region_size: int) -> str:
    vm = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    if not isinstance(vm, dict):
        return "r_0_0"
    v = vm.get(str(village_id))
    if not isinstance(v, dict):
        return "r_0_0"
    try:
        x = int(v.get("x") or 0)
        y = int(v.get("y") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        x = 0
        y = 0
    return _region_id_for_xy(x=x, y=y, region_size=region_size)


def _market_cross_region_fee_bp(workdir: str) -> int:
    """Extra fee in basis points when trade crosses regions.

    SSOT: world_config.market.cross_region_fee_bp (default 0)
    Applied only if market_e_enabled.
    """
    cfg = load_world_config(workdir)
    mk = (cfg.get("market") or {}) if isinstance(cfg, dict) else {}
    try:
        bp = int((mk.get("cross_region_fee_bp") or 0) if isinstance(mk, dict) else 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        bp = 0
    if bp < 0:
        bp = 0
    if bp > 5000:
        bp = 5000
    return int(bp)


def _apply_fee_bp_scalar(fee: Dict[str, int], bp: int) -> Dict[str, int]:
    """Scale a fee dict by (1 + bp/10000). Deterministic integer math."""
    if not isinstance(fee, dict) or not fee:
        return {}
    ibp = int(bp or 0)
    if ibp <= 0:
        return dict(fee)
    out: Dict[str, int] = {}
    for k, v in sorted(fee.items()):
        iv = int(v or 0)
        if iv <= 0:
            continue
        out[str(k)] = int((iv * (10000 + ibp)) // 10000)
    return out


def _market_wash_block_enabled(workdir: str) -> bool:
    try:
        wdoc = _read_json(Path(workdir) / "world.json", {})
        params = wdoc.get("params") if isinstance(wdoc, dict) else None
        return bool(params.get("market_block_wash") is True) if isinstance(params, dict) else False
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return False


def _market_hall_fee_reduction_bp(workdir: str, player_id: str) -> int:
    """Sprint D: market_hall reduces market fees by 10% per level (cap 50%).

    Controlled by world.params.buildings_d_enabled (default False).
    Returns reduction in basis points (0..5000).
    """
    try:
        wdoc = _read_json(Path(workdir) / "world.json", {})
        params = (wdoc.get("params") if isinstance(wdoc, dict) else None)
        d_enabled = bool((params.get("buildings_d_enabled") if isinstance(params, dict) else False))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        d_enabled = False
    if not d_enabled:
        return 0
    vdoc = _read_json(_villages_path(workdir), {"schema": "villages_v0", "villages": {}})
    vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    if not isinstance(vmap, dict):
        return 0
    max_lvl = 0
    for _vid in sorted(vmap.keys()):
        v = vmap.get(_vid)
        if not isinstance(v, dict):
            continue
        if str(v.get("owner_id") or "") != str(player_id):
            continue
        b = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
        lvl = int(b.get("market_hall", 0) or 0)
        if lvl > max_lvl:
            max_lvl = lvl
    if max_lvl <= 0:
        return 0
    return int(min(5000, int(max_lvl) * 1000))

def _apply_fee_reduction_bp(fee: Dict[str, int], reduction_bp: int) -> Dict[str, int]:
    if not isinstance(fee, dict) or not fee:
        return {}
    rbp = int(reduction_bp or 0)
    if rbp <= 0:
        return dict(fee)
    if rbp > 10000:
        rbp = 10000
    out: Dict[str, int] = {}
    for k, v in sorted(fee.items()):
        try:
            iv = int(v or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            iv = 0
        if iv <= 0:
            continue
        out[str(k)] = int((iv * (10000 - rbp)) // 10000)
    return out


def _listing_fee(workdir: str) -> Dict[str, int]:
    econ = _load_economy_state(workdir)
    fees = econ.get("fees") if isinstance(econ.get("fees"), dict) else {}
    raw = (fees.get("market_listing_fee") if isinstance(fees, dict) else None)
    if not isinstance(raw, dict) or not raw:
        cfg = load_world_config(workdir)
        mk = (cfg.get("market") or {}) if isinstance(cfg, dict) else {}
        raw = (mk.get("listing_fee") if isinstance(mk, dict) else None)
    if not isinstance(raw, dict) or not raw:
        return {}
    out: Dict[str, int] = {}
    for k, v in raw.items():
        kk = str(k)
        if kk == "crop":
            kk = "food"
        if kk not in RESOURCE_KEYS:
            continue
        try:
            iv = int(v or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            iv = 0
        if iv > 0:
            out[kk] = int(iv)
    return out

def _accept_fee(workdir: str) -> Dict[str, int]:
    econ = _load_economy_state(workdir)
    fees = econ.get("fees") if isinstance(econ.get("fees"), dict) else {}
    raw = (fees.get("market_accept_fee") if isinstance(fees, dict) else None)
    if not isinstance(raw, dict) or not raw:
        cfg = load_world_config(workdir)
        mk = (cfg.get("market") or {}) if isinstance(cfg, dict) else {}
        raw = (mk.get("accept_fee") if isinstance(mk, dict) else None)
    if not isinstance(raw, dict) or not raw:
        return {}
    out: Dict[str, int] = {}
    for k, v in raw.items():
        kk = str(k)
        if kk == "crop":
            kk = "food"
        if kk not in RESOURCE_KEYS:
            continue
        try:
            iv = int(v or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            iv = 0
        if iv > 0:
            out[kk] = int(iv)
    return out

def _max_offers_cap(workdir: str, fallback: int) -> int:
    econ = _load_economy_state(workdir)
    caps = econ.get("caps") if isinstance(econ.get("caps"), dict) else {}
    try:
        v = int(caps.get("max_offers_per_player") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        v = 0
    if v > 0:
        return int(v)
    return int(fallback)

def _max_daily_accepts_cap(workdir: str) -> int:
    econ = _load_economy_state(workdir)
    caps = econ.get("caps") if isinstance(econ.get("caps"), dict) else {}
    try:
        v = int(caps.get("max_daily_accepts") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        v = 0
    return max(0, int(v))

def _trade_travel_ticks(vdoc: Dict[str, Any], *, workdir: str, buyer_vid: str, seller_vid: str) -> int:
    cfg = load_world_config(workdir)
    mk = (cfg.get("market") or {}) if isinstance(cfg, dict) else {}
    base = int((mk.get("trade_travel_base_ticks") or 0) if isinstance(mk, dict) else 0)
    per_tile = int((mk.get("trade_travel_ticks_per_tile") or 0) if isinstance(mk, dict) else 0)
    if base <= 0 and per_tile <= 0:
        return 0
    vm = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    if not isinstance(vm, dict):
        raise MarketError("invalid_coords", "villages missing for travel")
    vb = vm.get(str(buyer_vid))
    vs = vm.get(str(seller_vid))
    if not isinstance(vb, dict) or not isinstance(vs, dict):
        raise MarketError("invalid_coords", "missing village coords for travel")
    try:
        bx = int((vb or {}).get("x") or 0)
        by = int((vb or {}).get("y") or 0)
        sx = int((vs or {}).get("x") or 0)
        sy = int((vs or {}).get("y") or 0)
    except (ValueError, TypeError):
        raise MarketError("invalid_coords", "non-int village coords for travel")
    dist = abs(int(bx) - int(sx)) + abs(int(by) - int(sy))
    return max(0, int(base) + int(per_tile) * int(dist))

def _split_trade(give2: Dict[str, int], get2: Dict[str, int]) -> Tuple[Dict[str, int], Dict[str, int], Dict[str, int], Dict[str, int]]:
    buyer_debit = {k: int(get2.get(k, 0)) for k in RESOURCE_KEYS if int(get2.get(k, 0) or 0) > 0}
    buyer_credit = {k: int(give2.get(k, 0)) for k in RESOURCE_KEYS if int(give2.get(k, 0) or 0) > 0}
    seller_debit = {k: int(give2.get(k, 0)) for k in RESOURCE_KEYS if int(give2.get(k, 0) or 0) > 0}
    seller_credit = {k: int(get2.get(k, 0)) for k in RESOURCE_KEYS if int(get2.get(k, 0) or 0) > 0}
    return buyer_debit, buyer_credit, seller_debit, seller_credit

def _offer_volume_units(give2: Dict[str, int], get2: Dict[str, int]) -> int:
    """Deterministic volume proxy for caps (sum of give+get)."""
    vol = 0
    for k in ("wood","clay","iron","food"):
        vol += int(give2.get(k, 0) or 0)
        vol += int(get2.get(k, 0) or 0)
    return int(vol)



@dataclass
class MarketError(Exception):
    code: str
    detail: str = ""
    meta: Optional[Dict[str, Any]] = None

    def __str__(self) -> str:
        return f"{self.code}: {self.detail}" if self.detail else self.code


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
        from aurion_core.canonical_json import canonical_dumps
        tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        # Fallback must remain deterministic and valid.
        tmp.write_text(
            json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
    tmp.replace(p)


def _append_jsonl(p: Path, obj: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        from aurion_core.canonical_json import canonical_dumps
        line = canonical_dumps(obj)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        line = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    with p.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _normalize_resources(obj: Any) -> Dict[str, int]:
    if not isinstance(obj, dict):
        raise MarketError("bad_resources", "resources must be an object")
    out: Dict[str, int] = {k: 0 for k in RESOURCE_KEYS}
    for k, v in obj.items():
        kk = str(k)
        if kk == "crop":
            kk = "food"
        if kk not in RESOURCE_KEYS:
            raise MarketError("bad_resources", f"unknown resource key: {kk}")
        try:
            iv = int(v)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            raise MarketError("bad_resources", f"resource {kk} must be int")
        if iv <= 0:
            raise MarketError("bad_resources", f"resource {kk} must be positive")
        out[kk] = int(out.get(kk, 0)) + iv
    return {k: int(v) for k, v in out.items() if int(v) != 0}


def _market_path(workdir: str) -> Path:
    return Path(workdir) / "market.json"


def _trade_journal_path(workdir: str) -> Path:
    return Path(workdir) / "trade_events.jsonl"


def _iter_trade_journal(workdir: str, *, tail: int) -> Tuple[Dict[str, Any], ...]:
    journal_p = _trade_journal_path(workdir)
    if not journal_p.exists():
        return ()
    try:
        lines = journal_p.read_text(encoding="utf-8").splitlines()[-int(tail):]
    except (OSError, ValueError, TypeError, UnicodeDecodeError) as e:
        raise MarketError("journal_corrupt", f"read failed: {e}") from e

    events: List[Dict[str, Any]] = []
    for line in lines:
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            raise MarketError("journal_corrupt", f"json parse failed: {e}") from e
        if not isinstance(ev, dict):
            raise MarketError("journal_corrupt", "non-object journal entry")
        events.append(ev)
    return tuple(events)


def _villages_path(workdir: str) -> Path:
    return Path(workdir) / "villages.json"


def _players_path(workdir: str) -> Path:
    return Path(workdir) / "players.json"


def _world_path(workdir: str) -> Path:
    return Path(workdir) / "world.json"


def _get_tick(workdir: str) -> int:
    w = _read_json(_world_path(workdir), {"tick": 0})
    try:
        return int(w.get("tick") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0

def _world_param_bool(workdir: str, key: str, default: bool) -> bool:
    """Read a boolean from world.json.params (SSOT).

    Deterministic: accepts explicit bool and legacy int 0/1; otherwise returns default.
    """
    wdoc = _read_json(_world_path(workdir), {})
    params = wdoc.get("params") if isinstance(wdoc, dict) else None
    if not isinstance(params, dict):
        return bool(default)
    v = params.get(str(key))
    if isinstance(v, bool):
        return bool(v)
    if isinstance(v, int) and not isinstance(v, bool):
        return int(v) == 1
    return bool(default)


def _world_param_int(workdir: str, key: str, default: int) -> int:
    """Read an int from world.json.params (SSOT).

    Deterministic: invalid values -> default.
    """
    wdoc = _read_json(_world_path(workdir), {})
    params = wdoc.get("params") if isinstance(wdoc, dict) else None
    if not isinstance(params, dict):
        return int(default)
    try:
        return int(params.get(str(key), default) or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return int(default)


def _player_alliance_tag(workdir: str, player_id: str) -> str | None:
    """Return alliance tag for player_id if alliances.json exists."""
    try:
        from game.mvp.alliances import get_member_tag
        return get_member_tag(str(workdir), str(player_id))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
        return None


def _fee_extra_bp(core_fee: Dict[str, int], bp: int) -> Dict[str, int]:
    """Compute extra fee dict = floor(core_fee * bp/10000) per key."""
    ibp = int(bp or 0)
    if ibp <= 0:
        return {}
    out: Dict[str, int] = {}
    for k, v in sorted(core_fee.items()):
        iv = int(v or 0)
        if iv <= 0:
            continue
        out[str(k)] = int((iv * ibp) // 10000)
    return out


def _add_fee_dict(a: Dict[str, int], b: Dict[str, int]) -> Dict[str, int]:
    """Return a+b per key (sorted keys on output)."""
    out: Dict[str, int] = {}
    keys = sorted(set([str(k) for k in a.keys()] + [str(k) for k in b.keys()]))
    for k in keys:
        out[k] = int(a.get(k, 0) or 0) + int(b.get(k, 0) or 0)
        if out[k] <= 0:
            out.pop(k, None)
    return out



def _find_village_id_for_player(workdir: str, player_id: str) -> Optional[str]:
    pdoc = _read_json(_players_path(workdir), {"players": {}})
    pm = pdoc.get("players") if isinstance(pdoc, dict) else {}
    if isinstance(pm, dict):
        rec = pm.get(str(player_id))
        if isinstance(rec, dict):
            vid = rec.get("village_id")
            if isinstance(vid, str) and vid.strip():
                return vid.strip()
    vdoc = _read_json(_villages_path(workdir), {"villages": {}})
    vm = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    if isinstance(vm, dict):
        for vid, vv in vm.items():
            if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id):
                return str(vid)
    return None


def _get_village_resources(vdoc: dict, village_id: str) -> Dict[str, int]:
    vm = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    if not isinstance(vm, dict):
        raise MarketError("bad_villages", "villages.json bad schema")
    v = vm.get(str(village_id))
    if not isinstance(v, dict):
        raise MarketError("village_not_found", f"village not found: {village_id}")
    res = v.get("resources")
    if not isinstance(res, dict):
        res = {}
        v["resources"] = res
    # normalize resource keys in-place (persistent)
    for k in RESOURCE_KEYS:
        try:
            res[k] = int(res.get(k) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            res[k] = 0
    return res


def _apply_delta(res: Dict[str, int], delta: Dict[str, int]) -> None:
    for k, dv in delta.items():
        if k not in RESOURCE_KEYS:
            continue
        res[k] = int(res.get(k, 0)) + int(dv or 0)
        if res[k] < 0:
            res[k] = 0


def _trade_id(payload: Dict[str, Any]) -> str:
    s = canonical_dumps(payload)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def _res_snapshot(res: Dict[str, int]) -> Dict[str, int]:
    return {k: int(res.get(k, 0)) for k in RESOURCE_KEYS}


def _same_snapshot(a: Dict[str, int], b: Dict[str, int]) -> bool:
    for k in RESOURCE_KEYS:
        if int(a.get(k, 0)) != int(b.get(k, 0)):
            return False
    return True


def create_offer(
    workdir: str,
    *,
    player_id: str,
    give: Any,
    get: Any,
    max_offers_per_player: int = 10,
    client_tx_id: Optional[str] = None,
) -> Dict[str, Any]:
    _assert_market_not_disabled(workdir)
    pid = str(player_id or "").strip()
    txid = str(client_tx_id or "").strip() or None
    if not pid:
        raise MarketError("missing_player_id")
    _assert_player_has_marketplace(workdir, pid)
    give2 = _normalize_resources(give)
    get2 = _normalize_resources(get)

    # Sprint E (gated): caps on offer volume proxy.
    if _market_e_enabled(workdir):
        econ = _load_economy_state(workdir)
        caps = econ.get("caps") if isinstance(econ.get("caps"), dict) else {}
        try:
            max_units = int(caps.get("max_offer_volume_units") or 0) if isinstance(caps, dict) else 0
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            max_units = 0
        if int(max_units) > 0:
            vol_units = _offer_volume_units(give2, get2)
            if int(vol_units) > int(max_units):
                raise MarketError("offer_volume_cap", f"max offer volume units = {int(max_units)}")

    mpath = _market_path(workdir)
    doc = _read_json(mpath, {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}})
    if not isinstance(doc, dict):
        doc = {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}}
    doc.setdefault("schema_version", 1)
    doc.setdefault("schema", "market_v0")
    doc.setdefault("seq", 1)
    offers = doc.get("offers")
    if not isinstance(offers, dict):
        offers = {}
        doc["offers"] = offers
    txr = doc.get("tx_results")
    if not isinstance(txr, dict):
        txr = {}
        doc["tx_results"] = txr
    per = txr.get(pid)
    if not isinstance(per, dict):
        per = {}
        txr[pid] = per
    if txid and txid in per and isinstance(per.get(txid), dict):
        return dict(per[txid])

    open_count = 0
    for _, off in offers.items():
        if isinstance(off, dict) and str(off.get("creator_id") or "") == pid and off.get("status") == "OPEN":
            open_count += 1
    cap = _max_offers_cap(workdir, int(max_offers_per_player))
    if open_count >= int(cap):
        raise MarketError("offer_cap_reached", f"max open offers per player = {cap}")

    seq = int(doc.get("seq") or 1)
    oid = f"m_{seq:06d}"
    doc["seq"] = int(seq) + 1
    tick = _get_tick(workdir)
    ttl = _offer_ttl_ticks(workdir)
    expires_tick = int(tick) + int(ttl) if int(ttl) > 0 else None

    # Listing fee sink (optional, deterministic).
    fee = _listing_fee(workdir)
    # Sprint D: market_hall fee reduction (optional, deterministic)
    red_bp = _market_hall_fee_reduction_bp(workdir, pid)
    if int(red_bp) > 0:
        fee = _apply_fee_reduction_bp(fee, int(red_bp))
    if fee:
        vpath = _villages_path(workdir)
        vdoc = _read_json(vpath, {"schema": "villages_v0", "villages": {}})
        seller_vid = _find_village_id_for_player(workdir, pid)
        if not seller_vid:
            raise MarketError("missing_village")
        vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
        if not isinstance(vmap, dict) or seller_vid not in vmap:
            raise MarketError("missing_village")
        vrec = vmap.get(seller_vid)
        if not isinstance(vrec, dict):
            raise MarketError("missing_village")
        res = vrec.get("resources")
        if not isinstance(res, dict):
            res = {}
            vrec["resources"] = res
        for k, v in fee.items():
            if int(res.get(k, 0)) < int(v):
                raise MarketError("insufficient_resources", f"listing fee missing {k}")
        for k, v in fee.items():
            res[k] = int(res.get(k, 0)) - int(v or 0)
        _write_json_atomic(vpath, vdoc)
        append_ledger_entry(workdir, {
            "tx_id": f"market|listing_fee|{tick}|{pid}|{oid}",
            "tick": int(tick),
            "reason": "market_listing_fee",
            "amount": dict(fee),
            "from": pid,
            "to": "sink",
            "category": "fee",
            "proof_hash": None,
        })
        # WORLD stats: fee sink accounting (deterministic).
        wpath = Path(workdir) / "world.json"
        wdoc = _read_json(wpath, {"schema": "world_v0", "tick": int(tick), "stats": {}})
        if not isinstance(wdoc, dict):
            wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
        st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        fee_total = 0
        for _k, _v in sorted(fee.items()):
            fee_total += int(_v or 0)
        st["sink_total"] = int(st.get("sink_total") or 0) + int(fee_total)
        wdoc["stats"] = st
        _write_json_atomic(wpath, wdoc)

    offers[oid] = {
        "creator_id": pid,
        "give": give2,
        "get": get2,
        "status": "OPEN",
        "created_tick": int(tick),
        "expires_tick": int(expires_tick) if expires_tick is not None else None,
        "listing_fee": fee,
    }
    _write_json_atomic(mpath, doc)

    # activity
    from game.mvp.event_types import MARKET_OFFER_CREATED
    append_event(workdir, event_type=MARKET_OFFER_CREATED, tick=int(tick), player_id=pid, payload={"offer_id": oid})
    res = {"ok": True, "offer_id": oid, "offer": dict(offers[oid])}
    if txid:
        per[txid] = dict(res)
        _write_json_atomic(mpath, doc)
    return res


def reconcile_trade_journal(workdir: str) -> Dict[str, Any]:
    """MVP reconciliation.

    - Releases stale LOCKED offers after ttl.
    - Completes trades with REQUEST but without COMMIT by applying deltas if villages are still at 'before' state,
      then marking offer TAKEN and appending COMMIT.
    """
    _assert_market_not_disabled(workdir)
    tick = _get_tick(workdir)
    ttl = _lock_ttl_ticks(workdir)
    journal_p = _trade_journal_path(workdir)

    mdoc = _read_json(_market_path(workdir), {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}})
    if not isinstance(mdoc, dict):
        mdoc = {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}}
    mdoc.setdefault("schema_version", 1)
    mdoc.setdefault("schema", "market_v0")
    mdoc.setdefault("seq", 1)
    offers = mdoc.get("offers")
    if not isinstance(offers, dict):
        offers = {}
        mdoc["offers"] = offers

    # release stale locks (no-op if already taken)
    released = 0
    expired = 0
    for oid, off in list(offers.items()):
        if not isinstance(off, dict):
            continue
        if off.get("status") == "IN_TRANSIT":
            continue
        exp = int(off.get("expires_tick") or 0)
        if exp > 0 and int(tick) >= exp and off.get("status") in ("OPEN", "LOCKED"):
            off["status"] = "EXPIRED"
            off["expired_tick"] = int(tick)
            for k in ("locked_by", "locked_tick", "client_tx_id"):
                off.pop(k, None)
            expired += 1
            continue
        if off.get("status") == "LOCKED":
            lt = int(off.get("locked_tick") or 0)
            if int(tick) - lt > int(_lock_ttl_ticks(workdir)):
                # if it has a trade_id, we'll try reconcile below; otherwise release
                if not str(off.get("trade_id") or "").strip():
                    off["status"] = "OPEN"
                    for k in ("locked_by", "locked_tick", "client_tx_id"):
                        off.pop(k, None)
                    released += 1

    commits = set()
    requests: Dict[str, Dict[str, Any]] = {}
    try:
        for ev in _iter_trade_journal(workdir, tail=10000):
            from game.mvp.event_types import TRADE_COMMITTED, TRADE_ACCEPT_REQUEST
            if ev.get("type") == TRADE_COMMITTED:
                commits.add(str(ev.get("trade_id") or ""))
            elif ev.get("type") == TRADE_ACCEPT_REQUEST:
                tid = str(ev.get("trade_id") or "")
                if tid:
                    requests[tid] = ev
    except MarketError as e:
        _write_market_disabled(workdir, code=e.code, detail=e.detail)
        return {"ok": False, "error": "market_disabled", "detail": f"{e.code}:{e.detail}"}

    reconciled = 0
    if requests:
        vpath = _villages_path(workdir)
        vdoc = _read_json(vpath, {"schema": "villages_v0", "villages": {}})
        if isinstance(vdoc, dict):
            for tid, req in list(requests.items())[-1000:]:
                if tid in commits:
                    continue
                oid = str(req.get("offer_id") or "")
                if not oid:
                    continue
                off = offers.get(oid)
                if not isinstance(off, dict):
                    continue
                # Only reconcile if offer references this trade_id or is still OPEN (rare)
                if str(off.get("trade_id") or "") not in ("", tid):
                    continue
                if off.get("status") == "IN_TRANSIT":
                    continue
                if off.get("status") not in ("LOCKED", "TAKEN", "OPEN"):
                    continue

                buyer_vid = str(req.get("buyer_vid") or "")
                seller_vid = str(req.get("seller_vid") or "")
                if not buyer_vid or not seller_vid:
                    continue

                buyer_res = _get_village_resources(vdoc, buyer_vid)
                seller_res = _get_village_resources(vdoc, seller_vid)
                buyer_before = req.get("buyer_before") if isinstance(req.get("buyer_before"), dict) else None
                seller_before = req.get("seller_before") if isinstance(req.get("seller_before"), dict) else None
                buyer_delta = req.get("buyer_delta") if isinstance(req.get("buyer_delta"), dict) else None
                seller_delta = req.get("seller_delta") if isinstance(req.get("seller_delta"), dict) else None

                if not (isinstance(buyer_before, dict) and isinstance(seller_before, dict) and isinstance(buyer_delta, dict) and isinstance(seller_delta, dict)):
                    continue

                # Apply deltas only if villages are still in 'before' state.
                if _same_snapshot(_res_snapshot(buyer_res), buyer_before) and _same_snapshot(_res_snapshot(seller_res), seller_before):
                    _apply_delta(buyer_res, buyer_delta)
                    _apply_delta(seller_res, seller_delta)
                    _write_json_atomic(vpath, vdoc)

                # Mark offer taken + store result for idempotency if present
                buyer_id = str(req.get("buyer_id") or "")
                seller_id = str(req.get("seller_id") or "")
                txid = str(req.get("client_tx_id") or "").strip() or None

                off["status"] = "TAKEN"
                off["taken_by"] = buyer_id
                off["taken_tick"] = int(req.get("tick") or tick)
                off["trade_id"] = tid
                off.pop("locked_by", None)
                off.pop("locked_tick", None)
                off["client_tx_id"] = txid

                result = {
                    "ok": True,
                    "offer_id": oid,
                    "trade_id": tid,
                    "buyer": {"player_id": buyer_id, "village_id": buyer_vid, "before": buyer_before, "after": _res_snapshot(buyer_res)},
                    "seller": {"player_id": seller_id, "village_id": seller_vid, "before": seller_before, "after": _res_snapshot(seller_res)},
                }
                if txid:
                    txr = off.get("tx_results")
                    if not isinstance(txr, dict):
                        txr = {}
                        off["tx_results"] = txr
                    txr[txid] = result

                _write_json_atomic(_market_path(workdir), mdoc)
                from game.mvp.event_types import TRADE_COMMITTED
                _append_jsonl(journal_p, {"type": TRADE_COMMITTED, "trade_id": tid, "offer_id": oid, "tick": int(tick)})
                reconciled += 1
                commits.add(tid)
    if released or reconciled or expired:
        _write_json_atomic(_market_path(workdir), mdoc)
    return {"ok": True, "released": int(released), "reconciled": int(reconciled), "expired": int(expired)}


def list_offers(workdir: str, *, status: str = "OPEN", limit: int = 0, player_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """List market offers (default: OPEN only).
    
    Args:
        workdir: Workdir path
        status: Filter by status ("OPEN", "TAKEN", "EXPIRED", "LOCKED", "ALL" or empty for all)
        limit: Maximum number of offers to return (0 = no limit)
        player_id: Filter to offers created by this player (None = all players)
    """
    mpath = _market_path(workdir)
    doc = _read_json(mpath, {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}})
    if not isinstance(doc, dict):
        return []
    offers = doc.get("offers")
    if not isinstance(offers, dict):
        return []
    # CONTRACT art.9 (2026-07-17): an offer past its TTL keeps status OPEN
    # until an accept touches it — listing it under OPEN rendered a dead
    # "Accept" card in the market modal (every click died offer_expired).
    # OPEN listing is time-aware; EXPIRED/ALL still expose them.
    current_tick = 0
    try:
        wdoc = _read_json(Path(workdir) / "world.json", {})
        current_tick = int((wdoc.get("tick") or 0) if isinstance(wdoc, dict) else 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        current_tick = 0
    out: List[Dict[str, Any]] = []
    # Deterministic sorting: primary by created_tick, secondary by offer_id
    sorted_items = sorted(
        offers.items(),
        key=lambda x: (
            int((x[1] or {}).get("created_tick") or 0) if isinstance(x[1], dict) else 0,
            str(x[0] or ""),
        ),
    )
    for oid, off in sorted_items:
        if not isinstance(off, dict):
            continue
        # Status filter
        if status and status.upper() != "ALL" and str(off.get("status") or "") != str(status):
            continue
        if status and status.upper() == "OPEN":
            try:
                _exp = int(off.get("expires_tick") or 0)
            except (TypeError, ValueError):
                _exp = 0
            if _exp > 0 and current_tick >= _exp:
                continue
        # Player filter
        if player_id and str(off.get("creator_id") or "") != str(player_id):
            continue
        off_copy = dict(off)
        off_copy["offer_id"] = str(oid)
        out.append(off_copy)
        # Limit
        if limit > 0 and len(out) >= limit:
            break
    return out


def accept_offer(
    workdir: str,
    *,
    player_id: str,
    offer_id: str,
    client_tx_id: Optional[str] = None,
) -> Dict[str, Any]:
    _assert_market_not_disabled(workdir)
    pid = str(player_id or "").strip()
    oid = str(offer_id or "").strip()
    txid = str(client_tx_id or "").strip() or None
    if not pid:
        raise MarketError("missing_player_id")
    _assert_player_has_marketplace(workdir, pid)
    if not oid:
        raise MarketError("missing_offer_id")

    tick = _get_tick(workdir)
    ttl = _lock_ttl_ticks(workdir)
    rr = reconcile_trade_journal(workdir)
    if isinstance(rr, dict) and rr.get("ok") is False:
        raise MarketError(str(rr.get("error") or "market_disabled"), str(rr.get("detail") or ""))

    # Idempotency check: if client_tx_id exists in recent trade events, return cached result
    if txid:
        idempotent_result = None
        try:
            recent_events = _iter_trade_journal(workdir, tail=200)
            for ev in recent_events:
                from game.mvp.event_types import TRADE_ACCEPT_REQUEST
                if ev.get("type") == TRADE_ACCEPT_REQUEST and str(ev.get("client_tx_id") or "") == str(txid):
                    # Found duplicate request - return idempotent response
                    # Check if we have a stored result in tx_results for full response
                    mpath_check = _market_path(workdir)
                    mdoc_check = _read_json(mpath_check, {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}})
                    offers_check = mdoc_check.get("offers") if isinstance(mdoc_check, dict) else {}
                    off_check = offers_check.get(oid) if isinstance(offers_check, dict) else None
                    if isinstance(off_check, dict):
                        txr_check = off_check.get("tx_results")
                        if isinstance(txr_check, dict) and txid in txr_check and isinstance(txr_check.get(txid), dict):
                            idempotent_result = dict(txr_check[txid])
                            idempotent_result["idempotent"] = True  # Mark as idempotent
                            break
                    # Fallback: minimal idempotent response
                    trade_id = ev.get("trade_id")
                    idempotent_result = {"ok": True, "idempotent": True, "offer_id": oid, "trade_id": trade_id, "client_tx_id": txid}
                    break
        except MarketError:
            # Market errors should propagate
            raise
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError):
            if _fail_closed_journal(workdir):
                raise MarketError("journal_corrupt", "idempotency_journal_read_failed")
            # If journal read fails and fail-closed is disabled, idempotency fallback continues with normal flow.
            idempotent_result = None
        if idempotent_result is not None:
            return idempotent_result

    mpath = _market_path(workdir)
    vpath = _villages_path(workdir)

    mdoc = _read_json(mpath, {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}})
    if not isinstance(mdoc, dict):
        mdoc = {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}}
    mdoc.setdefault("schema_version", 1)
    mdoc.setdefault("schema", "market_v0")
    mdoc.setdefault("seq", 1)
    offers = mdoc.get("offers")
    if not isinstance(offers, dict):
        offers = {}
        mdoc["offers"] = offers

    off = offers.get(oid)
    if not isinstance(off, dict):
        raise MarketError("offer_not_found")

    exp = int(off.get("expires_tick") or 0)
    if exp > 0 and int(tick) >= exp:
        off["status"] = "EXPIRED"
        off["expired_tick"] = int(tick)
        for k in ("locked_by", "locked_tick", "client_tx_id"):
            off.pop(k, None)
        _write_json_atomic(mpath, mdoc)
        raise MarketError("offer_expired")

    # Idempotency: if we have a stored result for this txid -> return it
    if txid:
        txr = off.get("tx_results")
        if isinstance(txr, dict) and txid in txr and isinstance(txr.get(txid), dict):
            return dict(txr[txid])

    # Handle taken/locked states
    if off.get("status") in ("TAKEN", "IN_TRANSIT"):
        if str(off.get("taken_by") or "") == pid:
            # If txid wasn't found above, return minimal already-taken response
            return {"ok": True, "already_taken": True, "offer_id": oid, "trade_id": off.get("trade_id")}
        raise MarketError("offer_taken")

    if off.get("status") == "LOCKED":
        lt = int(off.get("locked_tick") or 0)
        locked_by = str(off.get("locked_by") or "")
        if locked_by == pid:
            # allow retry by the same player (e.g. after timeout)
            pass
        elif int(tick) - lt <= int(ttl):
            raise MarketError("offer_locked", "locked", meta={"locked_by": locked_by, "locked_tick": int(lt), "stale_after_tick": int(lt) + int(ttl)})
        else:
            # stale lock: release and continue
            off["status"] = "OPEN"
            off.pop("locked_by", None)
            off.pop("locked_tick", None)
            off.pop("client_tx_id", None)
            _write_json_atomic(mpath, mdoc)

    if off.get("status") != "OPEN":
        raise MarketError("offer_not_open")

    seller = str(off.get("creator_id") or "").strip()
    if not seller:
        raise MarketError("bad_offer", "missing creator_id")
    if seller == pid:
        raise MarketError("cannot_accept_own_offer")

    # WAR trade rules (optional, deterministic; baseline-safe defaults)
    from game.mvp import wars as wars_mod
    war_id: str | None = None
    war_tax_bps = _world_param_int(workdir, "war_market_tax_bps", 0)
    if _world_param_bool(workdir, "war_embargo_enabled", False) or int(war_tax_bps) > 0:
        wars_doc = _read_json(Path(workdir) / "wars.json", {"schema": "wars_v1", "schema_version": 1, "wars": {}})
        war_id = wars_mod.find_active_war_id_between(wars_doc, a_id=str(pid), b_id=str(seller))
    if _world_param_bool(workdir, "war_embargo_enabled", False) and war_id is not None:
        raise MarketError("war_embargo", "active war trade blocked", meta={"war_id": str(war_id)})

    buyer_tag = _player_alliance_tag(workdir, str(pid))
    seller_tag = _player_alliance_tag(workdir, str(seller))
    alliance_trade_fee_reduction_bp = _world_param_int(workdir, "alliance_trade_fee_reduction_bp", 0)

    # Alliance wars (optional, deterministic; baseline-safe defaults)
    # Uses workdir/alliance_wars.json (schema alliance_wars_v1).
    alliance_war_id: str | None = None
    alliance_war_tax_bps = _world_param_int(workdir, "alliance_war_market_tax_bps", 0)
    if (buyer_tag and seller_tag) and (_world_param_bool(workdir, "alliance_war_embargo_enabled", False) or int(alliance_war_tax_bps) > 0):
        try:
            from game.mvp.alliance_wars import find_active_alliance_war_id_between
            awdoc = _read_json(Path(workdir) / "alliance_wars.json", {"schema": "alliance_wars_v1", "schema_version": 1, "wars": {}})
            alliance_war_id = find_active_alliance_war_id_between(awdoc, a_tag=str(buyer_tag), b_tag=str(seller_tag))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("ALLIANCE_WAR_LOAD_FAILED") from e
    if _world_param_bool(workdir, "alliance_war_embargo_enabled", False) and alliance_war_id is not None:
        raise MarketError("alliance_war_embargo", "alliance war trade blocked", meta={"war_id": str(alliance_war_id)})

    give2 = _normalize_resources(off.get("give"))
    get2 = _normalize_resources(off.get("get"))

    buyer_vid = _find_village_id_for_player(workdir, pid)
    seller_vid = _find_village_id_for_player(workdir, seller)
    if not buyer_vid or not seller_vid:
        raise MarketError("missing_village")

    vdoc = _read_json(vpath, {"schema": "villages_v0", "villages": {}})
    if not isinstance(vdoc, dict):
        raise MarketError("bad_villages", "villages.json bad schema")

    buyer_res = _get_village_resources(vdoc, buyer_vid)
    seller_res = _get_village_resources(vdoc, seller_vid)

    # Daily accept cap (deterministic window)
    cap_daily = _max_daily_accepts_cap(workdir)
    if cap_daily > 0:
        cfg = load_world_config(workdir)
        day_len = int(((cfg.get("metrics") or {}) if isinstance(cfg, dict) else {}).get("day_len") or 1000)
        day_len = max(1, day_len)
        day_start = (int(tick) // day_len) * day_len
        day_end = day_start + day_len - 1
        cnt = 0
        try:
            for ev in _iter_trade_journal(workdir, tail=20000):
                from game.mvp.event_types import TRADE_ACCEPT_REQUEST
                if ev.get("type") != TRADE_ACCEPT_REQUEST:
                    continue
                if str(ev.get("buyer_id") or "") != pid:
                    continue
                try:
                    et = int(ev.get("tick") or 0)
                except (ValueError, TypeError):
                    raise MarketError("journal_corrupt", "bad tick in journal entry")
                if et < day_start or et > day_end:
                    continue
                cnt += 1
                if cnt >= cap_daily:
                    raise MarketError("daily_accept_cap", f"max daily accepts = {cap_daily}")
        except MarketError as e:
            _write_market_disabled(workdir, code=e.code, detail=e.detail)
            raise MarketError("market_disabled", f"{e.code}:{e.detail}")

    # Sprint E (gated): wash-trade guard + daily volume cap.
    wash_suspected = False
    if _market_e_enabled(workdir):
        cfg = load_world_config(workdir)
        mk = (cfg.get("market") or {}) if isinstance(cfg, dict) else {}
        try:
            block_wash = bool(mk.get("block_wash") is True) if isinstance(mk, dict) else False
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            block_wash = False
        try:
            window = int((mk.get("wash_window_ticks") or 50) if isinstance(mk, dict) else 50)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            window = 50
        if window < 1:
            window = 50

        # Daily trade volume cap (sum of give+get per day).
        econ = _load_economy_state(workdir)
        caps = econ.get("caps") if isinstance(econ.get("caps"), dict) else {}
        try:
            cap_day_vol = int(caps.get("max_daily_volume_units") or 0) if isinstance(caps, dict) else 0
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            cap_day_vol = 0

        try:
            day_len = int(((cfg.get("metrics") or {}) if isinstance(cfg, dict) else {}).get("day_len") or 1000)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            day_len = 1000
        day_len = max(1, int(day_len))
        day_start = (int(tick) // int(day_len)) * int(day_len)
        day_end = int(day_start) + int(day_len) - 1

        vol_today = 0
        for ev in _iter_trade_journal(workdir, tail=2000):
            # Use request entries (contain parties and payload).
            if str(ev.get("type") or "") != "TRADE_ACCEPT_REQUEST":
                continue
            try:
                et = int(ev.get("tick") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                raise MarketError("journal_corrupt", "bad tick in journal entry")
            if et < int(day_start) or et > int(day_end):
                continue
            # Daily volume: only buyer side (pid).
            if str(ev.get("buyer_id") or "") == pid:
                g = ev.get("give") if isinstance(ev.get("give"), dict) else {}
                ge = ev.get("get") if isinstance(ev.get("get"), dict) else {}
                try:
                    vol_today += _offer_volume_units(g, ge)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    vol_today += 0
            # Wash detection: any same pair trade within window.
            if int(tick) - int(et) <= int(window):
                if str(ev.get("buyer_id") or "") == pid and str(ev.get("seller_id") or "") == seller:
                    wash_suspected = True
                if str(ev.get("buyer_id") or "") == seller and str(ev.get("seller_id") or "") == pid:
                    wash_suspected = True

        if int(cap_day_vol) > 0 and int(vol_today) >= int(cap_day_vol):
            raise MarketError("daily_volume_cap", f"max daily volume units = {int(cap_day_vol)}")

        if wash_suspected and block_wash:
            raise MarketError("wash_trade_blocked", "recent trade pair in window")

    for k, v in get2.items():
        if int(buyer_res.get(k, 0)) < int(v):
            raise MarketError("insufficient_resources", f"buyer missing {k}")
    accept_fee = _accept_fee(workdir)
    # Sprint D: market_hall fee reduction for buyer (optional, deterministic)
    red_bp = _market_hall_fee_reduction_bp(workdir, pid)
    if int(red_bp) > 0:
        accept_fee = _apply_fee_reduction_bp(accept_fee, int(red_bp))

    # Alliance internal trade discount (optional, deterministic)
    if buyer_tag and seller_tag and str(buyer_tag) == str(seller_tag):
        if int(alliance_trade_fee_reduction_bp) > 0:
            accept_fee = _apply_fee_reduction_bp(accept_fee, int(alliance_trade_fee_reduction_bp))
    # Research effects hook: market_fee_reduction_bp (gated by world_config.research.enable_effect_hooks)
    try:
        cfg_research = load_world_config(workdir)
        research_cfg = cfg_research.get("research") if isinstance(cfg_research.get("research"), dict) else {}
        if bool(research_cfg.get("enable_effect_hooks", False)):
            from game.mvp.research_effects_v1 import load_research_effects, get_effect_int
            research_effects = load_research_effects(workdir, pid)
            research_fee_reduction_bp = get_effect_int(research_effects, "market_fee_reduction_bp", 0)
            if research_fee_reduction_bp > 0:
                accept_fee = _apply_fee_reduction_bp(accept_fee, research_fee_reduction_bp)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Best-effort: don't fail market if research hook fails
        _ = e  # Explicitly acknowledge exception


    # Sprint E (gated): cross-region fee scalars + region identifiers.
    buyer_region = None
    seller_region = None
    cross_region_fee_total = 0
    if _market_e_enabled(workdir):
        rs = _market_region_size(workdir)
        buyer_region = _region_id_for_village(vdoc, village_id=str(buyer_vid), region_size=int(rs))
        seller_region = _region_id_for_village(vdoc, village_id=str(seller_vid), region_size=int(rs))
        if str(buyer_region) != str(seller_region):
            bp = _market_cross_region_fee_bp(workdir)
            if int(bp) > 0 and isinstance(accept_fee, dict) and accept_fee:
                before_fee = dict(accept_fee)
                accept_fee = _apply_fee_bp_scalar(accept_fee, int(bp))
                # compute extra as cross-region tax proxy
                for _k in sorted(accept_fee.keys()):
                    cross_region_fee_total += max(0, int(accept_fee.get(_k, 0) or 0) - int(before_fee.get(_k, 0) or 0))


    # WAR market tax (optional): adds extra fee to sink when parties are in active war
    accept_fee_core = dict(accept_fee) if isinstance(accept_fee, dict) else {}
    war_tax_fee: Dict[str, int] = {}
    war_tax_total = 0
    if war_id is not None and int(war_tax_bps) > 0 and accept_fee_core:
        war_tax_fee = _fee_extra_bp(accept_fee_core, int(war_tax_bps))
        accept_fee_core = _add_fee_dict(accept_fee_core, war_tax_fee)
        war_tax_total = int(sum(int(war_tax_fee[k]) for k in sorted(war_tax_fee.keys())))

    # Alliance WAR market tax (optional): additional extra fee when alliance tags are at war
    alliance_war_tax_fee: Dict[str, int] = {}
    alliance_war_tax_total = 0
    if alliance_war_id is not None and int(alliance_war_tax_bps) > 0 and accept_fee_core:
        alliance_war_tax_fee = _fee_extra_bp(accept_fee_core, int(alliance_war_tax_bps))
        accept_fee_core = _add_fee_dict(accept_fee_core, alliance_war_tax_fee)
        alliance_war_tax_total = int(sum(int(alliance_war_tax_fee[k]) for k in sorted(alliance_war_tax_fee.keys())))

    accept_fee = accept_fee_core
    if accept_fee:
        for k, v in accept_fee.items():
            if int(buyer_res.get(k, 0)) < int(v):
                raise MarketError("insufficient_resources", f"accept fee missing {k}")
    for k, v in give2.items():
        if int(seller_res.get(k, 0)) < int(v):
            raise MarketError("insufficient_resources", f"seller missing {k}")

    buyer_before = _res_snapshot(buyer_res)
    seller_before = _res_snapshot(seller_res)

    buyer_delta = {k: int(give2.get(k, 0)) - int(get2.get(k, 0)) for k in RESOURCE_KEYS if (give2.get(k, 0) or get2.get(k, 0))}
    seller_delta = {k: int(get2.get(k, 0)) - int(give2.get(k, 0)) for k in RESOURCE_KEYS if (give2.get(k, 0) or get2.get(k, 0))}
    for k, v in accept_fee.items():
        buyer_delta[k] = int(buyer_delta.get(k, 0)) - int(v)

    req_payload = {
        "offer_id": oid,
        "buyer_id": pid,
        "seller_id": seller,
        "buyer_vid": buyer_vid,
        "seller_vid": seller_vid,
        "give": give2,
        "get": get2,
        "tick": int(tick),
        "client_tx_id": txid,
        "buyer_before": buyer_before,
        "seller_before": seller_before,
        "buyer_delta": buyer_delta,
        "seller_delta": seller_delta,
        "wash_suspected": bool(wash_suspected),
        "buyer_region": str(buyer_region) if buyer_region is not None else None,
        "seller_region": str(seller_region) if seller_region is not None else None,
        "cross_region_fee_total": int(cross_region_fee_total),
        "war_id": str(war_id) if war_id is not None else None,
        "war_tax_bps": int(war_tax_bps),
        "war_tax_total": int(war_tax_total),
        "alliance_war_id": str(alliance_war_id) if alliance_war_id is not None else None,
        "alliance_war_tax_bps": int(alliance_war_tax_bps),
        "alliance_war_tax_total": int(alliance_war_tax_total),
        "buyer_alliance_tag": str(buyer_tag) if buyer_tag else None,
        "seller_alliance_tag": str(seller_tag) if seller_tag else None,
        "alliance_trade_fee_reduction_bp": int(alliance_trade_fee_reduction_bp),
    }
    tid = _trade_id({k: req_payload[k] for k in ("offer_id", "buyer_id", "seller_id", "buyer_vid", "seller_vid", "give", "get", "tick", "client_tx_id")})

    journal_p = _trade_journal_path(workdir)
    from game.mvp.event_types import TRADE_ACCEPT_REQUEST
    _append_jsonl(journal_p, {"type": TRADE_ACCEPT_REQUEST, "trade_id": tid, **req_payload})

    travel_ticks = _trade_travel_ticks(vdoc, workdir=workdir, buyer_vid=buyer_vid, seller_vid=seller_vid)
    arrive_tick = int(tick) + int(travel_ticks)

    # Accept fee sink (always accounted). For in-transit trades we must debit immediately;
    # for immediate swaps buyer_delta already includes the fee.
    if accept_fee:
        append_ledger_entry(
            workdir,
            {
                "tx_id": f"market|accept_fee|{tid}",
                "tick": int(tick),
                "reason": "market_accept_fee",
                "amount": dict(accept_fee_core),
                "from": pid,
                "to": "sink",
                "category": "fee",
                "proof_hash": None,
            },
        )

        if war_tax_fee:
            append_ledger_entry(
                workdir,
                {
                    "tx_id": f"market|war_tax|{tid}",
                    "tick": int(tick),
                    "reason": "market_war_tax",
                    "amount": {k: int(war_tax_fee[k]) for k in sorted(war_tax_fee.keys())},
                    "from": pid,
                    "to": "sink",
                    "category": "tax",
                    "proof_hash": None,
                },
            )
        if int(travel_ticks) > 0:
            for k, v in accept_fee.items():
                buyer_res[k] = int(buyer_res.get(k, 0) or 0) - int(v or 0)

    if int(travel_ticks) > 0:
        buyer_debit, buyer_credit, seller_debit, seller_credit = _split_trade(give2, get2)
        _apply_delta(buyer_res, {k: -int(v) for k, v in buyer_debit.items()})
        _apply_delta(seller_res, {k: -int(v) for k, v in seller_debit.items()})
        _write_json_atomic(vpath, vdoc)

        jobs = mdoc.get("jobs")
        if not isinstance(jobs, dict):
            jobs = {}
            mdoc["jobs"] = jobs
        jobs[tid] = {
            "trade_id": tid,
            "offer_id": oid,
            "status": "IN_TRANSIT",
            "created_tick": int(tick),
            "arrive_tick": int(arrive_tick),
            "buyer_id": pid,
            "seller_id": seller,
            "buyer_vid": buyer_vid,
            "seller_vid": seller_vid,
            "buyer_credit": buyer_credit,
            "seller_credit": seller_credit,
            "travel_ticks": int(travel_ticks),
        }
        off["status"] = "IN_TRANSIT"
        off["taken_by"] = pid
        off["taken_tick"] = int(tick)
        off["trade_id"] = tid
        off["arrive_tick"] = int(arrive_tick)
        off["travel_ticks"] = int(travel_ticks)
    else:
        # apply swap immediately
        _apply_delta(buyer_res, buyer_delta)
        _apply_delta(seller_res, seller_delta)
        _write_json_atomic(vpath, vdoc)

        # finalize offer + commit
        off["status"] = "TAKEN"
        off["taken_by"] = pid
        off["taken_tick"] = int(tick)
        off["trade_id"] = tid
        off.pop("locked_by", None)
        off.pop("locked_tick", None)
        _append_jsonl(journal_p, {"type": "TRADE_ACCEPT_COMMIT", "trade_id": tid, "offer_id": oid, "tick": int(tick)})

    buyer_after = _res_snapshot(buyer_res)
    seller_after = _res_snapshot(seller_res)

    result = {
        "ok": True,
        "offer_id": oid,
        "trade_id": tid,
        "buyer": {"player_id": pid, "village_id": buyer_vid, "before": buyer_before, "after": buyer_after},
        "seller": {"player_id": seller, "village_id": seller_vid, "before": seller_before, "after": seller_after},
        "travel_ticks": int(travel_ticks),
        "arrive_tick": int(arrive_tick) if int(travel_ticks) > 0 else int(tick),
    }
    if txid:
        txr = off.get("tx_results")
        if not isinstance(txr, dict):
            txr = {}
            off["tx_results"] = txr
        # Ensure idempotent flag is set for cached results
        result_with_idempotent = dict(result)
        result_with_idempotent["idempotent"] = False  # This is the first call
        txr[txid] = result_with_idempotent

    _write_json_atomic(mpath, mdoc)

    # activity (targets include both parties so /activity can show it for both)
    from game.mvp.event_types import MARKET_OFFER_ACCEPTED
    append_event(
        workdir,
        event_type=MARKET_OFFER_ACCEPTED,
        tick=int(tick),
        player_id=pid,
        targets=[seller],
        payload={"offer_id": oid, "seller_id": seller, "buyer_id": pid},
    )
    
    # KROK 51: Update alliance objective progress for both buyer and seller
    try:
        from game.mvp.alliance_objectives import update_alliance_objective_progress
        # Update for buyer
        update_alliance_objective_progress(
            workdir=workdir,
            player_id=pid,
            event_type="TRADE_COMPLETED",
            amount=1,
        )
        # Update for seller
        update_alliance_objective_progress(
            workdir=workdir,
            player_id=seller,
            event_type="TRADE_COMPLETED",
            amount=1,
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Best-effort: alliance objective update is non-critical
        # Log for ops visibility but don't fail the trade
        import sys
        print(f"[OPS_WARN] alliance_objective_progress update failed: {e}", file=sys.stderr)
    
    # KROK 78: Track weekly trades for both buyer and seller
    try:
        from game.mvp.weekly_stats import increment_trade
        world_doc = _read_json(Path(workdir) / "world.json", {"tick": 0})
        current_tick = int(world_doc.get("tick", 0) or 0)
        increment_trade(workdir, pid, current_tick)
        increment_trade(workdir, seller, current_tick)
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Best-effort: weekly stats tracking is non-critical, log for ops visibility
        import sys
        print(f"[OPS_WARN] weekly_stats increment_trade failed: {e}", file=sys.stderr)

    # WORLD stats (deterministic): aggregate trade_volume and sink_total (fees).
    try:
        wpath = Path(workdir) / "world.json"
        wdoc = _read_json(wpath, {"schema": "world_v0", "tick": int(tick), "stats": {}})
        if not isinstance(wdoc, dict):
            wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
        st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        # Volume proxy: total absolute resource delta for buyer (give+take).
        vol = 0
        for rk in ("wood", "clay", "iron", "food"):
            b0 = int((buyer_before or {}).get(rk, 0) or 0)
            b1 = int((buyer_after or {}).get(rk, 0) or 0)
            vol += abs(int(b1) - int(b0))
        st["trade_volume"] = int(st.get("trade_volume") or 0) + int(vol)

        # Sprint E (metrics-only): market aggregates (no behavior change)
        # - market_volume_total: alias of trade_volume
        # - market_tax_collected_total: sum of accept fees
        # - top_traded_items_total: counts traded quantities by key
        st["market_volume_total"] = int(st.get("market_volume_total") or 0) + int(vol)

        # Fee sink accounting (best-effort): accept_fee.
        try:
            fee_total = 0
            if isinstance(accept_fee, dict):
                for _k, _v in accept_fee.items():
                    fee_total += int(_v or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            fee_total = 0
        st["sink_total"] = int(st.get("sink_total") or 0) + int(fee_total)
        st["market_tax_collected_total"] = int(st.get("market_tax_collected_total") or 0) + int(fee_total)

        # Sprint I: per-player objective metrics (UX). market_trades for buyer+seller.


        if _ux_enabled_for_objectives(workdir):


                    try:


                        pp = st.get("per_player") if isinstance(st.get("per_player"), dict) else {}


                        if not isinstance(pp, dict):


                            pp = {}


                        for _pid in (str(pid), str(seller)):


                            if not _pid:


                                continue


                            ps = pp.get(_pid) if isinstance(pp.get(_pid), dict) else {}


                            if not isinstance(ps, dict):


                                ps = {}


                            ps["market_trades"] = int(ps.get("market_trades", 0) or 0) + 1


                            pp[_pid] = ps


                        st["per_player"] = pp


                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:


                        raise AssertionError("MARKET_PER_PLAYER_STATS_FAILED") from e

        # Sprint E (gated): cross-region tax / wash flags.
        if _market_e_enabled(workdir):
            st["market_cross_region_fee_total"] = int(st.get("market_cross_region_fee_total") or 0) + int(cross_region_fee_total)
            if wash_suspected:
                st["market_wash_suspected_total"] = int(st.get("market_wash_suspected_total") or 0) + 1
            # Per-region settlement treasury proxy (cross-region fee only).
            if buyer_region is not None:
                mrt = st.get("market_region_tax_total") if isinstance(st.get("market_region_tax_total"), dict) else {}
                if not isinstance(mrt, dict):
                    mrt = {}
                br = str(buyer_region)
                mrt[br] = int(mrt.get(br) or 0) + int(cross_region_fee_total)
                # canonicalize map
                st["market_region_tax_total"] = {k: int(mrt.get(k) or 0) for k in sorted(mrt.keys())}

        top = st.get("top_traded_items_total") if isinstance(st.get("top_traded_items_total"), dict) else {}
        if not isinstance(top, dict):
            top = {}
        # count quantities in give/get (resources + tradeable keys)
        for k, v in sorted(give2.items()):
            iv = int(v or 0)
            if iv > 0:
                top[str(k)] = int(top.get(str(k)) or 0) + int(iv)
        for k, v in sorted(get2.items()):
            iv = int(v or 0)
            if iv > 0:
                top[str(k)] = int(top.get(str(k)) or 0) + int(iv)
        st["top_traded_items_total"] = top

        # Sprint G (dominance v1): award points for trade volume (optional).
        try:
            from game.mvp.dominance_v1 import record_market_trade
            record_market_trade(wdoc, buyer_id=str(pid), seller_id=str(seller), volume_units=int(vol))
        except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            # ops-only warning; dominance is optional and must never break trade
            import sys
            print(f"[OPS_WARN] dominance record_market_trade failed: {e}", file=sys.stderr)

        # ops-only log (not part of truth/proof)
        try:
            ops_dir = Path(workdir) / "ops"
            ops_dir.mkdir(parents=True, exist_ok=True)
            ops_p = ops_dir / "market_metrics.jsonl"
            ops_entry = {
                "schema": "market_metrics_v1",
                "tick": int(tick),
                "offer_id": str(oid),
                "buyer_id": str(pid),
                "seller_id": str(seller),
                "volume": int(vol),
                "tax": int(fee_total),
                "wash_suspected": bool(wash_suspected),
                "buyer_region": str(buyer_region) if buyer_region is not None else None,
                "seller_region": str(seller_region) if seller_region is not None else None,
                "cross_region_fee_total": int(cross_region_fee_total),
                "give": {k: int(v) for k, v in sorted(give2.items()) if int(v or 0) > 0},
                "get": {k: int(v) for k, v in sorted(get2.items()) if int(v or 0) > 0},
            }
            with ops_p.open("a", encoding="utf-8") as f:
                f.write(canonical_dumps(ops_entry) + "\n")
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            # ops-only; never fail the trade
            _ = 0
        wdoc["stats"] = st
        _write_json_atomic(wpath, wdoc)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        import sys
        print(f"[OPS_WARN] world.stats update failed: {e}", file=sys.stderr)

    return result


def process_trade_jobs(workdir: str, *, tick: int) -> Dict[str, Any]:
    _assert_market_not_disabled(workdir)
    mpath = _market_path(workdir)
    vpath = _villages_path(workdir)
    mdoc = _read_json(mpath, {"schema_version": 1, "schema": "market_v0", "seq": 1, "offers": {}, "jobs": {}})
    if not isinstance(mdoc, dict):
        return {"ok": False, "changed": False, "delivered": 0}
    offers = mdoc.get("offers")
    if not isinstance(offers, dict):
        offers = {}
        mdoc["offers"] = offers
    jobs = mdoc.get("jobs")
    if not isinstance(jobs, dict):
        return {"ok": True, "changed": False, "delivered": 0}

    vdoc = _read_json(vpath, {"schema": "villages_v0", "villages": {}})
    if not isinstance(vdoc, dict):
        return {"ok": False, "changed": False, "delivered": 0}

    delivered = 0
    changed = False
    journal_p = _trade_journal_path(workdir)

    for tid, job in sorted(jobs.items(), key=lambda kv: str(kv[0])):
        if not isinstance(job, dict):
            continue
        if str(job.get("status") or "") != "IN_TRANSIT":
            continue
        arrive_tick = int(job.get("arrive_tick") or 0)
        if int(tick) < int(arrive_tick):
            continue
        buyer_vid = str(job.get("buyer_vid") or "")
        seller_vid = str(job.get("seller_vid") or "")
        if not buyer_vid or not seller_vid:
            continue
        buyer_res = _get_village_resources(vdoc, buyer_vid)
        seller_res = _get_village_resources(vdoc, seller_vid)
        buyer_credit = job.get("buyer_credit") if isinstance(job.get("buyer_credit"), dict) else {}
        seller_credit = job.get("seller_credit") if isinstance(job.get("seller_credit"), dict) else {}
        _apply_delta(buyer_res, buyer_credit)
        _apply_delta(seller_res, seller_credit)
        job["status"] = "DELIVERED"
        job["delivered_tick"] = int(tick)
        changed = True
        delivered += 1

        oid = str(job.get("offer_id") or "")
        off = offers.get(oid)
        if isinstance(off, dict) and off.get("status") == "IN_TRANSIT":
            off["status"] = "TAKEN"
            off["delivered_tick"] = int(tick)
        _append_jsonl(journal_p, {"type": "TRADE_ACCEPT_COMMIT", "trade_id": tid, "offer_id": oid, "tick": int(tick)})

    if changed:
        _write_json_atomic(vpath, vdoc)
        _write_json_atomic(mpath, mdoc)
    return {"ok": True, "changed": bool(changed), "delivered": int(delivered)}
