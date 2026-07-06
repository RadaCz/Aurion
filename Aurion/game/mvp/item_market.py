from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps

from .items import add_items, ensure_items_doc, transfer_items
from .world_config import load_world_config


ITEM_MARKET_SCHEMA = "item_market_v0"
ITEM_MARKET_SCHEMA_VERSION = 1


class ItemMarketError(RuntimeError):
    def __init__(self, code: str, message: str = "", meta: Optional[Dict[str, Any]] = None):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = str(code)
        self.message = str(message)
        self.meta = dict(meta or {})


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return dict(default)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return dict(default)


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")




def _bump_world_stat_int(workdir: str, *, tick: int, key: str, inc: int) -> None:
    """Best-effort SSOT stats bump in world.json."""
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
        bump_stats_int(st, str(key), int(inc))
        update_world_stats(workdir, tick=int(tick), updates=st)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
        return

def _market_path(workdir: str) -> Path:
    return Path(workdir) / "item_market.json"


def _journal_path(workdir: str) -> Path:
    return Path(workdir) / "ops" / "item_market_journal.jsonl"

def _offer_ttl_ticks(workdir: str) -> int:
    cfg = load_world_config(workdir)
    im = cfg.get("item_market") if isinstance(cfg, dict) else {}
    if not isinstance(im, dict):
        im = {}
    try:
        v = int(im.get("offer_ttl_ticks") or 0)
    except (ValueError, TypeError):
        v = 0
    if v < 0:
        v = 0
    return int(v)


def _fail_closed_journal(workdir: str) -> bool:
    cfg = load_world_config(workdir)
    im = cfg.get("item_market") if isinstance(cfg, dict) else {}
    if not isinstance(im, dict):
        return True
    return bool(im.get("fail_closed_journal", True))


def _wash_trade_cap_per_pair_per_day(workdir: str) -> int:
    cfg = load_world_config(workdir)
    im = cfg.get("item_market") if isinstance(cfg, dict) else {}
    if not isinstance(im, dict):
        return 0
    try:
        v = int(im.get("max_trades_per_pair_per_day") or 0)
    except (ValueError, TypeError):
        v = 0
    if v < 0:
        v = 0
    return int(v)


def _day_len_ticks(workdir: str) -> int:
    cfg = load_world_config(workdir)
    metrics = cfg.get("metrics") if isinstance(cfg, dict) else {}
    if not isinstance(metrics, dict):
        return 1000
    try:
        v = int(metrics.get("day_len") or 1000)
    except (ValueError, TypeError):
        v = 1000
    if v <= 0:
        v = 1000
    return int(v)


def _tail_lines(path: Path, *, max_bytes: int) -> List[str]:
    try:
        b = path.read_bytes()
    except (OSError, ValueError, TypeError):
        return []
    if int(max_bytes) > 0 and len(b) > int(max_bytes):
        b = b[-int(max_bytes):]
    try:
        s = b.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return []
    return s.splitlines()


def _idempotent_commit_from_journal(workdir: str, *, offer_id: str, buyer_id: str, client_tx_id: str) -> Optional[Dict[str, Any]]:
    if not client_tx_id:
        return None
    jp = _journal_path(workdir)
    if not jp.exists():
        return None
    try:
        lines = _tail_lines(jp, max_bytes=100_000)
    except (OSError, ValueError, TypeError, RuntimeError, AssertionError):
        if _fail_closed_journal(workdir):
            raise ItemMarketError("journal_corrupt", "journal_read_failed")
        return None
    for ln in reversed(lines[-500:]):
        ln = (ln or "").strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except (ValueError, TypeError, json.JSONDecodeError) as e:
            raise AssertionError("ITEM_MARKET_JOURNAL_SCAN_CONTINUE_FORBIDDEN") from e
        if not isinstance(obj, dict):
            continue
        if str(obj.get("type") or "") != "ITEM_TRADE_COMMIT":
            continue
        if str(obj.get("offer_id") or "") != str(offer_id):
            continue
        if str(obj.get("buyer_id") or "") != str(buyer_id):
            continue
        if str(obj.get("client_tx_id") or "") != str(client_tx_id):
            continue
        return obj
    return None


def _sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _offer_id(payload: Dict[str, Any]) -> str:
    return _sha256_hex("offer|" + canonical_dumps(payload))[:16]


def _trade_id(payload: Dict[str, Any]) -> str:
    return _sha256_hex("trade|" + canonical_dumps(payload))[:16]


def _normalize_items(x: Any) -> Dict[str, int]:
    out: Dict[str, int] = {}
    if not isinstance(x, Mapping):
        return out
    for k in sorted(x.keys()):
        try:
            v = int(x.get(k, 0) or 0)
        except (ValueError, TypeError) as e:
            raise AssertionError("ITEM_MARKET_WASH_CAP_SCAN_CONTINUE_FORBIDDEN") from e
        if v > 0:
            out[str(k)] = v
    return out




def _is_tradeable_item_id(workdir: str, item_id: str) -> bool:
    """Fail-closed tradeability check.
    Rule:
      1) item_id must be registered as tradeable in game/config/item_registry_v1.json
      2) world_config.item_market allow/deny prefixes apply as additional restrictions
    """
    iid = str(item_id or "").strip()
    if not iid:
        return False

    # Registry SSOT (prevents "prefix-only" bypass).
    try:
        from .item_registry import require_tradeable_item_id
        require_tradeable_item_id(iid)
    except (AssertionError, OSError, ValueError, TypeError):
        return False

    # World-config restrictions (fail-closed).
    try:
        cfg = load_world_config(workdir)
        im = (cfg.get("item_market") or {}) if isinstance(cfg, dict) else {}
        allow = im.get("tradeable_prefixes") if isinstance(im, dict) else None
        deny = im.get("non_tradeable_prefixes") if isinstance(im, dict) else None
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return False

    allow2 = [str(x) for x in allow] if isinstance(allow, list) else []
    deny2 = [str(x) for x in deny] if isinstance(deny, list) else []
    for d in sorted(deny2):
        if d and iid.startswith(d):
            return False
    for a in sorted(allow2):
        if a and iid.startswith(a):
            return True
    return False

def create_offer(
    workdir: str,
    *,
    tick: int,
    player_id: str,
    give: Any,
    want: Any,
    want_premium: int = 0,
    client_tx_id: str = "",
) -> Dict[str, Any]:
    """Create an item market offer.

    give: items seller gives (must exist in seller inventory)
    want: items buyer gives
    """
    # Role-based market access check
    try:
        from .market_guards import check_market_role_access
        access = check_market_role_access(str(player_id), "create_offer", workdir=workdir)
        if not access.get("allowed"):
            raise ItemMarketError("insufficient_role", f"Role {access.get('role')} cannot create offers")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("ITEM_MARKET_FEE_COMPUTE_FAILED") from e
    
    ensure_items_doc(workdir)
    give2 = _normalize_items(give)
    want2 = _normalize_items(want)
    try:
        wp = int(want_premium or 0)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("ITEM_MARKET_WANT_PREMIUM_INVALID") from e
    if wp < 0:
        raise AssertionError("ITEM_MARKET_WANT_PREMIUM_NEGATIVE")
    if not give2:
        raise ItemMarketError("missing_give")
    if not want2 and int(wp) <= 0:
        raise ItemMarketError("missing_want")
    # Tradeability whitelist (fail-closed)
    for iid in sorted(set(list(give2.keys()) + list(want2.keys()))):
        if not _is_tradeable_item_id(workdir, iid):
            raise ItemMarketError("item_not_tradeable")

    payload = {
        "tick": int(tick),
        "seller_id": str(player_id),
        "give": give2,
        "want": want2,
        "want_premium": int(wp),
        "client_tx_id": str(client_tx_id or ""),
    }
    oid = _offer_id(payload)
    mp = _market_path(workdir)
    doc = _read_json(mp, {"schema": ITEM_MARKET_SCHEMA, "schema_version": ITEM_MARKET_SCHEMA_VERSION, "seq": 1, "offers": {}})
    offers = doc.get("offers")
    if not isinstance(offers, dict):
        offers = {}
        doc["offers"] = offers
    if oid in offers:
        return {"ok": True, "offer_id": oid, "idempotent": True}

    # Validate seller owns give items (fail-closed)
    from .items import spend_items

    chk = spend_items(workdir=workdir, player_id=str(player_id), items=give2)
    if not chk.get("ok"):
        raise ItemMarketError(chk.get("code") or "insufficient_item")
    # refund (offer is OPEN, items are not escrowed in MVP)
    add_items(workdir=workdir, player_id=str(player_id), items=give2)

    ttl = _offer_ttl_ticks(workdir)
    expires_tick = int(tick) + int(ttl) if int(ttl) > 0 else None

    offers[oid] = {
        "status": "OPEN",
        "created_tick": int(tick),
        "expires_tick": int(expires_tick) if expires_tick is not None else None,
        "seller_id": str(player_id),
        "give": give2,
        "want": want2,
        "want_premium": int(wp),
        "client_tx_id": str(client_tx_id or ""),
    }
    doc["seq"] = int(doc.get("seq", 1) or 1) + 1
    _write_json(mp, doc)
    return {"ok": True, "offer_id": oid, "offer": dict(offers[oid])}


def list_offers(workdir: str, *, status: str = "OPEN", limit: int = 0, player_id: Optional[str] = None) -> List[Dict[str, Any]]:
    mp = _market_path(workdir)
    doc = _read_json(mp, {"schema": ITEM_MARKET_SCHEMA, "schema_version": ITEM_MARKET_SCHEMA_VERSION, "seq": 1, "offers": {}})
    offers = doc.get("offers")
    if not isinstance(offers, dict):
        return []
    out: List[Dict[str, Any]] = []
    for oid, off in sorted(offers.items(), key=lambda it: (int((it[1] or {}).get("created_tick", 0) or 0), str(it[0]))):
        if not isinstance(off, dict):
            continue
        if status and str(off.get("status") or "") != str(status):
            continue
        if player_id is not None and str(off.get("seller_id") or "") != str(player_id):
            continue
        c = dict(off)
        c["offer_id"] = str(oid)
        out.append(c)
        if int(limit or 0) > 0 and len(out) >= int(limit):
            break
    return out


def accept_offer(
    workdir: str,
    *,
    tick: int,
    buyer_id: str,
    offer_id: str,
    client_tx_id: str = "",
) -> Dict[str, Any]:
    ensure_items_doc(workdir)
    oid = str(offer_id or "").strip()
    if not oid:
        raise ItemMarketError("missing_offer_id")
    mp = _market_path(workdir)
    doc = _read_json(mp, {"schema": ITEM_MARKET_SCHEMA, "schema_version": ITEM_MARKET_SCHEMA_VERSION, "seq": 1, "offers": {}})
    offers = doc.get("offers")
    if not isinstance(offers, dict):
        raise ItemMarketError("offer_not_found")
    off = offers.get(oid)
    if not isinstance(off, dict):
        raise ItemMarketError("offer_not_found")

    # Idempotency via journal (fail-closed if configured)
    txid = str(client_tx_id or "").strip()
    if txid:
        ev = _idempotent_commit_from_journal(workdir, offer_id=oid, buyer_id=str(buyer_id), client_tx_id=txid)
        if isinstance(ev, dict):
            return {"ok": True, "idempotent": True, "offer_id": oid, "trade_id": ev.get("trade_id"), "buyer_id": str(buyer_id), "seller_id": str(ev.get("seller_id") or "")}

    if str(off.get("status") or "") != "OPEN":
        raise ItemMarketError("offer_not_open")

    exp = int(off.get("expires_tick") or 0)
    if exp > 0 and int(tick) >= exp:
        off["status"] = "EXPIRED"
        off["expired_tick"] = int(tick)
        doc["seq"] = int(doc.get("seq", 1) or 1) + 1
        _write_json(mp, doc)
        raise ItemMarketError("offer_expired")

    seller_id = str(off.get("seller_id") or "")
    if not seller_id:
        raise ItemMarketError("bad_offer")
    if seller_id == str(buyer_id):
        _bump_world_stat_int(workdir, tick=int(tick), key="self_trade_rejects_total", inc=1)
        raise ItemMarketError("cannot_accept_own_offer")

    # Wash-trading guard (optional): cap trades per buyer/seller pair per day.
    cap = _wash_trade_cap_per_pair_per_day(workdir)
    if cap > 0:
        day_len = _day_len_ticks(workdir)
        day_id = int(int(tick) // int(day_len))
        # Pair key is symmetric (A<->B).
        pair_key = "|".join(sorted([str(buyer_id), str(seller_id)]))
        prev = 0
        jp2 = _journal_path(workdir)
        if jp2.exists():
            try:
                lines2 = _tail_lines(jp2, max_bytes=200_000)
            except (OSError, ValueError, TypeError, RuntimeError, AssertionError):
                if _fail_closed_journal(workdir):
                    raise ItemMarketError("journal_corrupt", "journal_read_failed")
                lines2 = []
            for ln2 in reversed(lines2[-1000:]):
                ln2 = (ln2 or "").strip()
                if not ln2:
                    continue
                try:
                    obj2 = json.loads(ln2)
                except (ValueError, TypeError, json.JSONDecodeError) as e:
                    raise AssertionError("ITEM_MARKET_EXPORT_CONTINUE_FORBIDDEN") from e
                if not isinstance(obj2, dict):
                    continue
                if str(obj2.get("type") or "") != "ITEM_TRADE_COMMIT":
                    continue
                a2 = str(obj2.get("buyer_id") or "")
                b2 = str(obj2.get("seller_id") or "")
                pk2 = "|".join(sorted([a2, b2]))
                if pk2 != pair_key:
                    continue
                try:
                    t2 = int(obj2.get("tick") or 0)
                except (ValueError, TypeError):
                    t2 = 0
                if int(t2) // int(day_len) != int(day_id):
                    continue
                prev += 1
                if prev >= cap:
                    break
        if prev >= cap:
            _bump_world_stat_int(workdir, tick=int(tick), key="wash_trade_rejects_total", inc=1)
            _bump_world_stat_int(workdir, tick=int(tick), key="pair_trade_caps_hit_total", inc=1)
            raise ItemMarketError("wash_trade_cap")

    # Anti-hoarding guard (alert, ne block)
    give = _normalize_items(off.get("give"))
    want = _normalize_items(off.get("want"))
    try:
        from .market_guards import check_anti_hoarding
        for item_id, qty in sorted(want.items()):
            hoarding = check_anti_hoarding(workdir, str(buyer_id), str(item_id), int(qty or 0))
            if hoarding.get("warning"):
                # Log warning but don't block
                _bump_world_stat_int(workdir, tick=int(tick), key="hoarding_warnings_total", inc=1)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("ITEM_MARKET_WALLET_SETTLEMENT_FAILED") from e
    try:
        want_premium = int(off.get("want_premium") or 0)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("ITEM_MARKET_OFFER_WANT_PREMIUM_INVALID") from e
    if want_premium < 0:
        raise AssertionError("ITEM_MARKET_OFFER_WANT_PREMIUM_NEGATIVE")
    if not give or (not want and int(want_premium) <= 0):
        raise ItemMarketError("bad_offer")

    # Tradeability whitelist (fail-closed)
    for iid in sorted(set(list(give.keys()) + list(want.keys()))):
        if not _is_tradeable_item_id(workdir, iid):
            raise ItemMarketError("item_not_tradeable")

    payload = {
        "tick": int(tick),
        "offer_id": oid,
        "buyer_id": str(buyer_id),
        "seller_id": seller_id,
        "give": give,
        "want": want,
        "want_premium": int(want_premium),
        "client_tx_id": str(client_tx_id or ""),
    }
    tid = _trade_id(payload)

    # Atomic transfer: buyer gives want-items and/or premium settlement to seller, seller gives give-items to buyer.
    if want:
        x1 = transfer_items(workdir=workdir, seller_id=str(buyer_id), buyer_id=seller_id, items=want)
        if not x1.get("ok"):
            raise ItemMarketError(x1.get("code") or "buyer_insufficient")

    if int(want_premium) > 0:
        from game.mvp.wallet import append_wallet_event_deduped
        from game.mvp.world_config import load_world_config

        cfg2 = load_world_config(workdir)
        im = cfg2.get("item_market") if isinstance(cfg2, dict) else {}
        cur = str((im or {}).get("settlement_currency") or "premium")
        fee_bp_base = int((im or {}).get("premium_fee_bp") or 0)
        fee_min = int((im or {}).get("premium_fee_min") or 0)
        if fee_bp_base < 0:
            raise AssertionError("ITEM_MARKET_PREMIUM_FEE_BP_NEGATIVE")
        if fee_min < 0:
            raise AssertionError("ITEM_MARKET_PREMIUM_FEE_MIN_NEGATIVE")
        
        # Apply research identity fee reduction
        fee_bp = int(fee_bp_base)
        try:
            from .research_identity import apply_research_identity_to_market
            market_mods = apply_research_identity_to_market(workdir, str(buyer_id), base_fee_bp=int(fee_bp_base))
            fee_bp = int(market_mods.get("effective_fee_bp", fee_bp_base))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("ITEM_MARKET_STATS_UPDATE_FAILED") from e
        
        fee = int(int(want_premium) * int(fee_bp) // 10000) if int(fee_bp) > 0 else 0
        if int(fee) < int(fee_min):
            fee = int(fee_min)
        if fee < 0:
            fee = 0
        pay_to_seller = int(want_premium) - int(fee)
        if pay_to_seller < 0:
            pay_to_seller = 0

        tx_base = f"item_market|settlement|{oid}|{tid}|{str(buyer_id)}|{seller_id}|{txid}"
        # buyer -> seller
        ok1 = append_wallet_event_deduped(workdir, event={
            "tx_id": tx_base + "|pay",
            "tick": int(tick),
            "reason": "item_market_settlement",
            "from": str(buyer_id),
            "to": seller_id,
            "amount": {cur: int(pay_to_seller)},
        })
        if not ok1:
            raise AssertionError("ITEM_MARKET_SETTLEMENT_DUPLICATE_TX")
        if int(fee) > 0:
            append_wallet_event_deduped(workdir, event={
                "tx_id": tx_base + "|fee",
                "tick": int(tick),
                "reason": "item_market_fee",
                "from": str(buyer_id),
                "to": "sink",
                "amount": {cur: int(fee)},
            })

        # SSOT world.stats: premium economy metrics (in-season visibility).
        _bump_world_stat_int(workdir, tick=int(tick), key="premium_trade_volume_total", inc=int(want_premium))
        if int(fee) > 0:
            _bump_world_stat_int(workdir, tick=int(tick), key="premium_fees_total", inc=int(fee))
            _bump_world_stat_int(workdir, tick=int(tick), key="premium_sunk_total", inc=int(fee))
    x2 = transfer_items(workdir=workdir, seller_id=seller_id, buyer_id=str(buyer_id), items=give)
    if not x2.get("ok"):
        # refund buyer->seller item transfer (premium ledger is append-only; do not roll back)
        if want:
            transfer_items(workdir=workdir, seller_id=seller_id, buyer_id=str(buyer_id), items=want)
        raise ItemMarketError(x2.get("code") or "seller_insufficient")

    off["status"] = "TAKEN"
    off["taken_tick"] = int(tick)
    off["buyer_id"] = str(buyer_id)
    off["trade_id"] = tid
    doc["seq"] = int(doc.get("seq", 1) or 1) + 1
    _write_json(mp, doc)

    jp = _journal_path(workdir)
    jp.parent.mkdir(parents=True, exist_ok=True)
    jp.write_text("", encoding="utf-8") if not jp.exists() else None
    with jp.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps({"type": "ITEM_TRADE_COMMIT", "trade_id": tid, "offer_id": oid, "tick": int(tick), "buyer_id": str(buyer_id), "seller_id": seller_id, "client_tx_id": str(client_tx_id or "")}) + "\n")

    key_traded: Dict[str, int] = {}
    for iid, qty in sorted(give.items()):
        if str(iid).startswith("key/dungeon_t"):
            key_traded[str(iid)] = int(key_traded.get(str(iid), 0) or 0) + int(qty or 0)
    for iid, qty in sorted(want.items()):
        if str(iid).startswith("key/dungeon_t"):
            key_traded[str(iid)] = int(key_traded.get(str(iid), 0) or 0) + int(qty or 0)
    if key_traded:
        # Legacy audit (backward compatibility)
        ops = Path(workdir) / "ops"
        ops.mkdir(parents=True, exist_ok=True)
        kp = ops / "keys_audit.jsonl"
        with kp.open("a", encoding="utf-8") as f:
            f.write(canonical_dumps({
                "type": "KEY_TRADED",
                "tick": int(tick),
                "trade_id": str(tid),
                "buyer_id": str(buyer_id),
                "seller_id": str(seller_id),
                "items": dict(key_traded),
            }) + "\n")
        # New unified audit (keys_audit_v1) - attribute to buyer (taker)
        try:
            from game.mvp.keys_audit_v1 import append_key_audit_event
            for iid, qty in sorted(key_traded.items(), key=lambda kv: str(kv[0])):
                append_key_audit_event(
                    workdir=str(workdir),
                    tick=int(tick),
                    kind="trade",
                    player_id=str(buyer_id),
                    item_id=str(iid),
                    qty=int(qty),
                    meta={"source": "item_market", "trade_id": str(tid), "seller_id": str(seller_id), "role": "buyer"},
                )
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            # Best-effort: audit write failure should not break trade
            _ = e  # Explicitly acknowledge exception

        # SSOT world.stats: keys traded totals.
        try:
            from game.mvp.metrics import bump_stats_int, bump_stats_map, key_tier_from_item_id, update_world_stats
            wpath = Path(workdir) / "world.json"
            try:
                wdoc = json.loads(wpath.read_text(encoding="utf-8")) if wpath.exists() else {"schema": "world_v0", "tick": int(tick), "stats": {}}
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
            st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
            if not isinstance(st, dict):
                st = {}
            for _iid, _q in sorted(key_traded.items()):
                bump_stats_int(st, "keys_traded_total", int(_q))
                tier = key_tier_from_item_id(str(_iid))
                if tier:
                    bump_stats_map(st, "keys_traded_by_tier", str(tier), int(_q))
            update_world_stats(workdir, tick=int(tick), updates=st)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("ITEM_MARKET_JOURNAL_WRITE_FAILED") from e
    # WORLD: alliance objective progress is part of SSOT and must not swallow.
    try:
        from game.mvp.alliance_objectives import update_alliance_objective_progress
        update_alliance_objective_progress(workdir=workdir, player_id=str(buyer_id), event_type="ITEM_TRADE_COMPLETED", amount=1)
        update_alliance_objective_progress(workdir=workdir, player_id=str(seller_id), event_type="ITEM_TRADE_COMPLETED", amount=1)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("ALLIANCE_OBJECTIVE_UPDATE_FAILED") from e

    # WORLD stats (deterministic): aggregate item trade volume.
    wpath = Path(workdir) / "world.json"
    wdoc = _read_json(wpath, {"schema": "world_v0", "tick": int(tick), "stats": {}})
    if not isinstance(wdoc, dict):
        wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
    st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
    if not isinstance(st, dict):
        st = {}
    vol = 0
    for _iid, _qty in sorted(give.items()):
        vol += int(_qty or 0)
    for _iid, _qty in sorted(want.items()):
        vol += int(_qty or 0)
    st["item_trade_volume"] = int(st.get("item_trade_volume") or 0) + int(vol)
    wdoc["stats"] = st
    _write_json(wpath, wdoc)

    return {"ok": True, "offer_id": oid, "trade_id": tid, "buyer_id": str(buyer_id), "seller_id": seller_id}
