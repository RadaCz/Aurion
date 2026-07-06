from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class HeroMarketError(AssertionError):
    """Fail-closed errors for hero market MVP."""


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        obj = json.load(f)
    return obj if isinstance(obj, dict) else {}


def load_hero_market_doc(*, workdir: str) -> Dict[str, Any]:
    p = Path(workdir) / "hero_market.json"
    if not p.exists():
        return {"schema": "hero_market_v1", "schema_version": 1, "seq": 0, "offers": []}
    doc = _read_json(p)
    if str(doc.get("schema") or "") != "hero_market_v1":
        raise HeroMarketError("HERO_MARKET_BAD_SCHEMA")
    offers = doc.get("offers")
    if offers is None:
        doc["offers"] = []
    elif not isinstance(offers, list):
        raise HeroMarketError("HERO_MARKET_BAD_OFFERS")
    if not isinstance(doc.get("seq"), int):
        doc["seq"] = 0
    return doc


def _find_inventory_item(*, inv_doc: Dict[str, Any], item_id: str) -> Optional[Dict[str, Any]]:
    items = inv_doc.get("items") if isinstance(inv_doc.get("items"), list) else []
    for it in items:
        if isinstance(it, dict) and str(it.get("item_id") or "") == str(item_id):
            return it
    return None


def _remove_inventory_item(*, inv_doc: Dict[str, Any], item_id: str) -> bool:
    items = inv_doc.get("items") if isinstance(inv_doc.get("items"), list) else []
    out: List[Dict[str, Any]] = []
    removed = False
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get("item_id") or "") == str(item_id) and not removed:
            removed = True
            continue
        out.append(it)
    inv_doc["items"] = out
    return removed


def _find_offer(*, market_doc: Dict[str, Any], offer_id: str) -> Optional[Dict[str, Any]]:
    offers = market_doc.get("offers") if isinstance(market_doc.get("offers"), list) else []
    for off in offers:
        if isinstance(off, dict) and str(off.get("offer_id") or "") == str(offer_id):
            return off
    return None


def list_hero_gear_offer(
    *,
    workdir: str,
    seller_id: str,
    item_id: str,
    price_gold: int,
    tick: int,
    tx_id: str,
    repo_root: Path,
    inv_doc: Dict[str, Any],
    write_json_cb,
) -> Tuple[bool, Dict[str, Any]]:
    """List a HERO_GEAR equipment item for GOLD.

    Determinism:
      - offer_id is derived from hero_market.seq (monotonic) and tx_id
      - escrow is modeled by removing the item from inventory and storing a snapshot inside the offer
      - idempotence is handled by tx_id stored on offer (if repeated, returns same offer result)

    Returns (applied, result).
    """
    if int(price_gold) <= 0:
        return False, {"applied": False, "rejected": True, "reason": "hero_market_price_invalid"}

    mdoc = load_hero_market_doc(workdir=workdir)

    # tx-idempotence for listing
    offers = mdoc.get("offers") if isinstance(mdoc.get("offers"), list) else []
    for off in offers:
        if isinstance(off, dict) and str(off.get("list_tx_id") or "") == str(tx_id):
            return True, {"applied": True, "offer_id": str(off.get("offer_id") or ""), "idempotent": True}

    it = _find_inventory_item(inv_doc=inv_doc, item_id=item_id)
    if not isinstance(it, dict):
        return False, {"applied": False, "rejected": True, "reason": "hero_market_item_not_found", "item_id": str(item_id)}
    if str(it.get("owner_id") or "") != str(seller_id):
        return False, {"applied": False, "rejected": True, "reason": "hero_market_not_owner"}
    if str(it.get("type") or "") != "equipment":
        return False, {"applied": False, "rejected": True, "reason": "hero_market_not_equipment"}

    # Gear law gate: only HERO_GEAR tradeable here.
    try:
        from game.gear.gear_law import load_game_law_registry, load_gear_law_contract, classify_item_key

        _ = load_game_law_registry(repo_root=repo_root)
        law = load_gear_law_contract(repo_root=repo_root)

        # Fail-closed: do not allow listing equipped items (anti-exploit).
        # D2: equipped state is per-player (equipped_by_player); the guard covers
        # every player's loadout plus any un-migrated legacy map.
        from game.gear.hero_gear_state_v1 import all_equipped_item_ids
        if str(item_id) in set(all_equipped_item_ids(inv_doc)):
            return False, {"reason": "hero_market_item_equipped"}
        cls = classify_item_key(key=str(it.get("key") or ""), repo_root=repo_root, law=law)
    except ImportError as e:
        raise HeroMarketError("HERO_MARKET_GEAR_LAW_IMPORT_FAILED") from e

    ic = str(cls.get("item_class") or "")
    if ic != "HERO_GEAR":
        return False, {
            "applied": False,
            "rejected": True,
            "reason": "hero_market_forbidden_item_class",
            "item_class": ic or "UNKNOWN",
        }

    if not _remove_inventory_item(inv_doc=inv_doc, item_id=item_id):
        return False, {"applied": False, "rejected": True, "reason": "hero_market_item_remove_failed"}

    seq = int(mdoc.get("seq") or 0)
    offer_id = f"hm_{seq+1}_{str(tx_id)[:8]}"
    offer = {
        "schema": "hero_market_offer_v1",
        "offer_id": offer_id,
        "status": "OPEN",
        "seller_id": str(seller_id),
        "price": {"currency": "GOLD", "amount": int(price_gold)},
        "created_tick": int(tick),
        "list_tx_id": str(tx_id),
        "item": {
            "item_id": str(it.get("item_id") or ""),
            "key": str(it.get("key") or ""),
            "rarity": (str(it.get("rarity") or "") or None),
            "slot": (str(it.get("slot") or "") or None),
            "rng_stats": (it.get("rng_stats") if isinstance(it.get("rng_stats"), dict) else None),
        },
        "escrow_snapshot": it,
    }

    mdoc["seq"] = seq + 1
    offers.append(offer)
    mdoc["offers"] = offers

    write_json_cb(Path(workdir) / "hero_market.json", mdoc)
    write_json_cb(Path(workdir) / "inventory.json", inv_doc)
    return True, {"applied": True, "offer_id": offer_id}


def buy_hero_gear_offer(
    *,
    workdir: str,
    buyer_id: str,
    offer_id: str,
    tick: int,
    tx_id: str,
    inv_doc: Dict[str, Any],
    write_json_cb,
) -> Tuple[bool, Dict[str, Any]]:
    """Buy an OPEN hero market offer.

    Effects:
      - Deduped by tx_id (wallet + offer state)
      - GOLD transfer: buyer -> seller, fee -> sink
      - Item transferred from escrow snapshot to buyer inventory
    """
    mdoc = load_hero_market_doc(workdir=workdir)
    off = _find_offer(market_doc=mdoc, offer_id=offer_id)
    if not isinstance(off, dict):
        return False, {"applied": False, "rejected": True, "reason": "hero_market_offer_not_found"}

    # tx-idempotence for buy (if already applied, return stable result)
    if str(off.get("buy_tx_id") or "") == str(tx_id):
        return True, {"applied": True, "idempotent": True, "offer_id": str(offer_id)}

    if str(off.get("status") or "") != "OPEN":
        return False, {"applied": False, "rejected": True, "reason": "hero_market_offer_not_open"}

    seller_id = str(off.get("seller_id") or "")
    if not seller_id:
        return False, {"applied": False, "rejected": True, "reason": "hero_market_bad_offer"}
    if str(buyer_id) == seller_id:
        return False, {"applied": False, "rejected": True, "reason": "hero_market_self_buy_forbidden"}

    price = off.get("price") if isinstance(off.get("price"), dict) else {}
    if str(price.get("currency") or "") != "GOLD":
        return False, {"applied": False, "rejected": True, "reason": "hero_market_bad_currency"}
    amt = int(price.get("amount") or 0)
    if amt <= 0:
        return False, {"applied": False, "rejected": True, "reason": "hero_market_bad_price"}

    # Fee is world-configurable (basis points), applied on BUY.
    # Fee is paid by buyer and routed to a sink account.
    from game.mvp.world_config import load_world_config

    cfg = load_world_config(workdir)
    hmcfg = cfg.get("hero_market") if isinstance(cfg, dict) else {}
    hmcfg = hmcfg if isinstance(hmcfg, dict) else {}

    fee_bp_raw = hmcfg.get("fee_bp")
    fee_min_raw = hmcfg.get("fee_min")
    sink_acct = str(hmcfg.get("fee_sink_account") or "sink")

    if not sink_acct:
        return False, {"applied": False, "rejected": True, "reason": "hero_market_bad_fee_sink"}

    try:
        fee_bp = int(fee_bp_raw or 0)
    except (ValueError, TypeError):
        fee_bp = -1
    if fee_bp < 0 or fee_bp > 10000:
        return False, {"applied": False, "rejected": True, "reason": "hero_market_bad_fee_bp"}

    try:
        fee_min = int(fee_min_raw or 0)
    except (ValueError, TypeError):
        fee_min = -1
    if fee_min < 0:
        return False, {"applied": False, "rejected": True, "reason": "hero_market_bad_fee_min"}

    # Market law contract: fee config must be within allowed bounds (fail-closed).
    try:
        from game.market.market_law import load_market_law_contract, hero_market_fee_constraints, hero_market_fee_sink_must_be_wallet_sink
        repo_root = Path(__file__).resolve().parents[2]
        mkt = load_market_law_contract(repo_root=repo_root)
        cons = hero_market_fee_constraints(contract=mkt)
        bp_min = int(cons.get("fee_bp_min", 0))
        bp_max = int(cons.get("fee_bp_max", 10000))
        fm_min = int(cons.get("fee_min_min", 0))
        fm_max = int(cons.get("fee_min_max", 1000000))
        if int(fee_bp) < int(bp_min) or int(fee_bp) > int(bp_max):
            return False, {"applied": False, "rejected": True, "reason": "hero_market_fee_config_out_of_contract"}
        if int(fee_min) < int(fm_min) or int(fee_min) > int(fm_max):
            return False, {"applied": False, "rejected": True, "reason": "hero_market_fee_config_out_of_contract"}
        if hero_market_fee_sink_must_be_wallet_sink(contract=mkt):
            # Use wallet's deterministic default sink set when world_config
            # doesn't explicitly configure sink_accounts.
            from game.mvp.wallet import _wallet_sink_accounts
            sinks = _wallet_sink_accounts(workdir)
            if str(sink_acct) not in sinks:
                return False, {"applied": False, "rejected": True, "reason": "hero_market_fee_sink_not_wallet_sink"}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
        return False, {"applied": False, "rejected": True, "reason": "hero_market_market_law_unavailable"}

    fee = (amt * fee_bp) // 10000
    if fee < fee_min:
        fee = int(fee_min)
    if fee > amt:
        return False, {"applied": False, "rejected": True, "reason": "hero_market_bad_fee"}
    pay = int(amt) - int(fee)

    # Wallet ledger (deduped by tx_id)
    from game.mvp.wallet import append_wallet_event_deduped

    did = append_wallet_event_deduped(
        workdir,
        event={
            "schema": "wallet_event_v1",
            "tx_id": str(tx_id) + "|pay",
            "tick": int(tick),
            "from": str(buyer_id),
            "to": str(seller_id),
            "amount": {"GOLD": int(pay)},
            "reason": "hero_market_buy",
            "meta": {"offer_id": str(offer_id)},
        },
    )
    if not did:
        # payment already applied => treat as idempotent
        return True, {"applied": True, "idempotent": True, "offer_id": str(offer_id)}

    _ = append_wallet_event_deduped(
        workdir,
        event={
            "schema": "wallet_event_v1",
            "tx_id": str(tx_id) + "|fee",
            "tick": int(tick),
            "from": str(buyer_id),
            "to": str(sink_acct),
            "amount": {"GOLD": int(fee)},
            "reason": "hero_market_fee",
            "meta": {"offer_id": str(offer_id)},
        },
    )

    esc = off.get("escrow_snapshot") if isinstance(off.get("escrow_snapshot"), dict) else {}
    if not isinstance(esc, dict) or str(esc.get("item_id") or "") == "":
        raise HeroMarketError("HERO_MARKET_ESCROW_MISSING")

    esc = dict(esc)
    esc["owner_id"] = str(buyer_id)
    esc["source"] = {"kind": "hero_market_buy", "offer_id": str(offer_id)}

    inv_items = inv_doc.get("items") if isinstance(inv_doc.get("items"), list) else []
    inv_items.append(esc)
    inv_doc["items"] = inv_items

    off["status"] = "SOLD"
    off["buyer_id"] = str(buyer_id)
    off["sold_tick"] = int(tick)
    off["buy_tx_id"] = str(tx_id)

    write_json_cb(Path(workdir) / "hero_market.json", mdoc)
    write_json_cb(Path(workdir) / "inventory.json", inv_doc)
    return True, {"applied": True, "offer_id": str(offer_id), "paid": int(pay), "fee": int(fee)}


def cancel_hero_gear_offer(
    *,
    workdir: str,
    seller_id: str,
    offer_id: str,
    tick: int,
    tx_id: str,
    inv_doc: Dict[str, Any],
    write_json_cb,
) -> Tuple[bool, Dict[str, Any]]:
    """Cancel an OPEN offer and return escrowed item to seller.

    Determinism:
      - idempotence by tx_id (cancel_tx_id)
      - state transition OPEN -> CANCELLED only

    Returns (applied, result).
    """
    mdoc = load_hero_market_doc(workdir=workdir)
    off = _find_offer(market_doc=mdoc, offer_id=str(offer_id))
    if not isinstance(off, dict):
        return False, {"applied": False, "rejected": True, "reason": "hero_market_offer_not_found"}

    # tx-idempotence for cancel
    if str(off.get("cancel_tx_id") or "") == str(tx_id):
        return True, {"applied": True, "idempotent": True, "offer_id": str(offer_id)}

    if str(off.get("status") or "") != "OPEN":
        return False, {"applied": False, "rejected": True, "reason": "hero_market_offer_not_open"}

    if str(off.get("seller_id") or "") != str(seller_id):
        return False, {"applied": False, "rejected": True, "reason": "hero_market_not_seller"}

    esc = off.get("escrow_snapshot") if isinstance(off.get("escrow_snapshot"), dict) else {}
    if not isinstance(esc, dict) or str(esc.get("item_id") or "") == "":
        raise HeroMarketError("HERO_MARKET_ESCROW_MISSING")

    esc = dict(esc)
    esc["owner_id"] = str(seller_id)
    esc["source"] = {"kind": "hero_market_cancel", "offer_id": str(offer_id)}

    inv_items = inv_doc.get("items") if isinstance(inv_doc.get("items"), list) else []
    inv_items.append(esc)
    inv_doc["items"] = inv_items

    off["status"] = "CANCELLED"
    off["cancel_tick"] = int(tick)
    off["cancel_tx_id"] = str(tx_id)

    write_json_cb(Path(workdir) / "hero_market.json", mdoc)
    write_json_cb(Path(workdir) / "inventory.json", inv_doc)
    return True, {"applied": True, "offer_id": str(offer_id)}
