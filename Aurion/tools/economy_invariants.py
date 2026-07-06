"""Offline economy invariant checks (file-based workdir).

Usage:
  python tools/economy_invariants.py --workdir <path>

Checks:
- no negative resources in villages
- resources do not exceed computed cap (base + warehouse*200 + storage_bonus)
- market trade REQUEST entries conserve totals (buyer_delta + seller_delta == 0 per resource)
- score_bonus is non-negative if present

Outputs a JSON report and exits non-zero if violations exist.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from aurion_core.path_policy import guard_repo_write

from typing import Any, Dict, List


RES_KEYS = ("wood", "clay", "iron", "food")


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] tools swallowed exception', str(e))
        return default


def _village_cap(world: dict, village: dict) -> int:
    params = (world.get("params") or {}) if isinstance(world, dict) else {}
    base = int(params.get("resource_cap", 500) or 500)
    b = (village.get("buildings") or {}) if isinstance(village.get("buildings"), dict) else {}
    wh = int(b.get("warehouse", 0) or 0)
    bonus = int(village.get("storage_bonus", 0) or 0)
    return int(base + wh * 200 + bonus)


def check_workdir(workdir: str) -> Dict[str, Any]:
    wd = Path(workdir)
    world = _read_json(wd / "world.json", {})
    villages_doc = _read_json(wd / "villages.json", {"villages": {}})
    vmap = villages_doc.get("villages") if isinstance(villages_doc, dict) else {}

    problems: List[dict] = []

    # resources non-negative and capped
    if isinstance(vmap, dict):
        for vid, v in vmap.items():
            if not isinstance(v, dict):
                continue
            res = (v.get("resources") or {}) if isinstance(v.get("resources"), dict) else {}
            cap = _village_cap(world, v)
            for k in RES_KEYS:
                try:
                    val = int(res.get(k, 0) or 0)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    val = 0
                if val < 0:
                    problems.append({"kind": "negative_resource", "village_id": str(vid), "resource": k, "value": val})
                if val > cap:
                    problems.append({"kind": "resource_over_cap", "village_id": str(vid), "resource": k, "value": val, "cap": cap})



    # hero shard invariants (crafting loop v1)
    hp = wd / "heroes.json"
    if hp.exists():
        try:
            hd = json.loads(hp.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            hd = {}
        items = hd.get("items") if isinstance(hd, dict) else None
        if isinstance(items, list):
            for h in items:
                if not isinstance(h, dict):
                    continue
                shards = h.get("shards")
                if shards is None:
                    continue
                if not isinstance(shards, dict):
                    problems.append({"kind": "hero_shards_invalid", "hero_id": str(h.get("hero_id") or "")})
                    continue
                total = 0
                for sk, sv in shards.items():
                    try:
                        v = int(sv or 0)
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                        v = 0
                    total += v
                    if v < 0:
                        problems.append({"kind": "hero_shard_negative", "hero_id": str(h.get("hero_id") or ""), "shard": str(sk), "value": v})
                    if v > 2000:
                        problems.append({"kind": "hero_shard_over_cap", "hero_id": str(h.get("hero_id") or ""), "shard": str(sk), "value": v, "cap": 2000})
                if total > 5000:
                    problems.append({"kind": "hero_shard_total_over_cap", "hero_id": str(h.get("hero_id") or ""), "total": total, "cap": 5000})
    # market.json consistency invariants (KROK 17)
    market_path = wd / "market.json"
    if market_path.exists():
        try:
            market_doc = json.loads(market_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            market_doc = {}
        offers = market_doc.get("offers") if isinstance(market_doc, dict) else {}
        if isinstance(offers, dict):
            valid_statuses = {"OPEN", "LOCKED", "TAKEN", "IN_TRANSIT", "EXPIRED"}
            for offer_id, offer in offers.items():
                if not isinstance(offer, dict):
                    problems.append({"kind": "market_offer_invalid", "offer_id": str(offer_id)})
                    continue
                status = str(offer.get("status") or "")
                if status not in valid_statuses:
                    problems.append({"kind": "market_offer_invalid_status", "offer_id": str(offer_id), "status": status})
                if status == "LOCKED":
                    if not offer.get("locked_by"):
                        problems.append({"kind": "market_offer_locked_missing_by", "offer_id": str(offer_id)})
                    if not offer.get("locked_tick"):
                        problems.append({"kind": "market_offer_locked_missing_tick", "offer_id": str(offer_id)})
                if status == "TAKEN":
                    if not offer.get("taken_by"):
                        problems.append({"kind": "market_offer_taken_missing_by", "offer_id": str(offer_id)})
                    if not offer.get("taken_tick"):
                        problems.append({"kind": "market_offer_taken_missing_tick", "offer_id": str(offer_id)})

    # market conservation from journal
    jp = wd / "trade_events.jsonl"
    request_events = {}  # track REQUEST events by trade_id
    if jp.exists():
        try:
            lines = jp.read_text(encoding="utf-8").splitlines()[-20000:]
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            lines = []
        for line in lines:
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                continue
            if not isinstance(ev, dict):
                continue
            ev_type = str(ev.get("type") or "")
            trade_id = str(ev.get("trade_id") or "")
            ev_tick = int(ev.get("tick") or 0)
            
            if ev_type == "TRADE_ACCEPT_REQUEST":
                if trade_id:
                    request_events[trade_id] = {"tick": ev_tick, "event": ev}
                bd = ev.get("buyer_delta") if isinstance(ev.get("buyer_delta"), dict) else {}
                sd = ev.get("seller_delta") if isinstance(ev.get("seller_delta"), dict) else {}
                for k in RES_KEYS:
                    b = int(bd.get(k, 0) or 0)
                    s = int(sd.get(k, 0) or 0)
                    if b + s != 0:
                        problems.append({"kind": "trade_non_conserving", "trade_id": trade_id, "resource": k, "buyer_delta": b, "seller_delta": s})
            elif ev_type in ("TRADE_ACCEPT_COMMIT", "TRADE_ACCEPT_ABORT"):
                # Check that REQUEST exists and COMMIT/ABORT is within reasonable time
                if trade_id and trade_id in request_events:
                    req_tick = request_events[trade_id]["tick"]
                    if ev_tick < req_tick:
                        problems.append({"kind": "trade_commit_before_request", "trade_id": trade_id, "request_tick": req_tick, "commit_tick": ev_tick})
                    elif ev_tick - req_tick > 100:  # Allow up to 100 ticks for reconciliation
                        problems.append({"kind": "trade_commit_too_late", "trade_id": trade_id, "request_tick": req_tick, "commit_tick": ev_tick, "delay": ev_tick - req_tick})
        
        # Check for REQUEST events without COMMIT/ABORT (within last 100 ticks)
        current_tick = int(world.get("tick", 0) or 0)
        for trade_id, req_info in request_events.items():
            req_tick = req_info["tick"]
            if current_tick - req_tick > 100:  # Only check recent requests
                # Check if COMMIT/ABORT exists
                found_commit = False
                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        ev = json.loads(line)
                        if isinstance(ev, dict) and str(ev.get("trade_id") or "") == trade_id:
                            ev_type = str(ev.get("type") or "")
                            if ev_type in ("TRADE_ACCEPT_COMMIT", "TRADE_ACCEPT_ABORT"):
                                found_commit = True
                                break
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError):
                        continue
                if not found_commit:
                    problems.append({"kind": "trade_request_without_commit", "trade_id": trade_id, "request_tick": req_tick, "current_tick": current_tick})

    # score_bonus non-negative
    players_doc = _read_json(wd / "players.json", {"players": {}})
    pm = players_doc.get("players") if isinstance(players_doc, dict) else {}
    if isinstance(pm, dict):
        for pid, rec in pm.items():
            if not isinstance(rec, dict):
                continue
            if "score_bonus" in rec:
                try:
                    sb = int(rec.get("score_bonus") or 0)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    sb = 0
                if sb < 0:
                    problems.append({"kind": "negative_score_bonus", "player_id": str(pid), "value": sb})


    # shards / inventory / consumables invariants (v184)
    SHARD_CAP_PER_TYPE = 2000
    SHARD_CAP_TOTAL = 5000
    hp = wd / "heroes.json"
    if hp.exists():
        heroes_doc = _read_json(hp, {"schema": "heroes_v1", "items": []})
        items_h = heroes_doc.get("items") if isinstance(heroes_doc, dict) else None
        if isinstance(items_h, list):
            for h in items_h:
                if not isinstance(h, dict):
                    continue
                hero_id = str(h.get("hero_id") or "")

                # Mana should never be negative.
                if "mana" in h:
                    try:
                        mana = int(h.get("mana") or 0)
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                        mana = 0
                    if mana < 0:
                        problems.append({"kind": "negative_mana", "hero_id": hero_id, "value": mana})

                # Inventory quantities (scrolls/tokens/items) should never be negative.
                inv = h.get("inventory")
                if inv is not None:
                    if not isinstance(inv, list):
                        problems.append({"kind": "inventory_invalid", "hero_id": hero_id})
                    else:
                        for it in inv:
                            if not isinstance(it, dict):
                                continue
                            itype = str(it.get("type") or "")
                            key = str(it.get("key") or "")
                            try:
                                qty = int(it.get("qty") or 0)
                            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                                qty = 0
                            if qty < 0:
                                problems.append({"kind": "inventory_negative_qty", "hero_id": hero_id, "type": itype, "key": key, "value": qty})
                            if qty == 0:
                                problems.append({"kind": "inventory_zero_qty_entry", "hero_id": hero_id, "type": itype, "key": key})

                shards = h.get("shards")
                if shards is None:
                    continue
                if not isinstance(shards, dict):
                    problems.append({"kind": "shards_invalid", "hero_id": hero_id})
                    continue
                total = 0
                for sk, sv in shards.items():
                    try:
                        val = int(sv or 0)
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                        val = 0
                    if val < 0:
                        problems.append({"kind": "negative_shards", "hero_id": hero_id, "shard": str(sk), "value": val})
                    if val > SHARD_CAP_PER_TYPE:
                        problems.append({"kind": "shards_over_cap_type", "hero_id": hero_id, "shard": str(sk), "value": val, "cap": SHARD_CAP_PER_TYPE})
                    total += max(0, val)
                if total > SHARD_CAP_TOTAL:
                    problems.append({"kind": "shards_over_cap_total", "hero_id": hero_id, "total": total, "cap": SHARD_CAP_TOTAL})
    

    # report consumption checks (v185)
    reports_dir = wd / "reports"
    if reports_dir.exists() and reports_dir.is_dir():
        for rp in sorted(reports_dir.glob("*.json")):
            try:
                rep = json.loads(rp.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                continue
            if not isinstance(rep, dict):
                continue

            schema = str(rep.get("schema") or "")
            effects = rep.get("effects") if isinstance(rep.get("effects"), list) else []

            def _has_inv_remove(itype: str, key: str, qty: int) -> bool:
                for e in effects:
                    if not isinstance(e, dict):
                        continue
                    if e.get("type") != "inventory_remove":
                        continue
                    it = e.get("item") if isinstance(e.get("item"), dict) else {}
                    if str(it.get("type") or "") != itype:
                        continue
                    if str(it.get("key") or "") != key:
                        continue
                    try:
                        q = int(it.get("qty") or 0)
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                        q = 0
                    if q == int(qty):
                        return True
                return False

            def _shards_delta_total(shard_key: str) -> int:
                tot = 0
                for e in effects:
                    if not isinstance(e, dict):
                        continue
                    if e.get("type") != "shards_delta":
                        continue
                    d = e.get("delta") if isinstance(e.get("delta"), dict) else {}
                    if shard_key in d:
                        try:
                            tot += int(d.get(shard_key) or 0)
                        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                            print('[OPS_WARN] tools swallowed exception', str(e))
                            pass
                return int(tot)

            # SPELL_CAST: if scroll_key present, must have inventory_remove(scroll, key, 1)
            if schema == "spell_cast_report_v0":
                sk = str(rep.get("scroll_key") or "").strip()
                if sk:
                    if not _has_inv_remove("scroll", sk, 1):
                        problems.append({"kind": "spell_missing_scroll_consumption", "report": rp.name, "scroll_key": sk})

            # GEAR_TRANSFORM: must consume equipment gear_key x count
            if schema == "gear_transform_report_v0":
                gk = str(rep.get("gear_key") or "").strip()
                try:
                    cnt = int(rep.get("count") or 0)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    cnt = 0
                if gk and cnt > 0:
                    if not _has_inv_remove("equipment", gk, cnt):
                        problems.append({"kind": "gear_transform_missing_consumption", "report": rp.name, "gear_key": gk, "need": cnt})

            # CRAFT: shard requirements must appear as negative shards_delta
            if schema == "craft_report_v0":
                req_shards = rep.get("shards") if isinstance(rep.get("shards"), dict) else {}
                for shard_key, shard_need in req_shards.items():
                    try:
                        need = int(shard_need or 0)
                    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                        need = 0
                    if need > 0:
                        got = _shards_delta_total(str(shard_key))
                        if got != -need:
                            problems.append({"kind": "craft_shards_delta_mismatch", "report": rp.name, "shard": str(shard_key), "need": need, "delta": got})

            # SALVAGE: must record positive shards delta
            if schema == "salvage_report_v0":
                st = str(rep.get("shard_type") or "").strip()
                try:
                    amt = int(rep.get("shards") or 0)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    amt = 0
                if st and amt > 0:
                    got = _shards_delta_total(st)
                    if got != amt:
                        problems.append({"kind": "salvage_shards_delta_mismatch", "report": rp.name, "shard": st, "need": amt, "delta": got})

    return {
        "ok": len(problems) == 0,
        "workdir": str(wd),
        "problems": problems,
    }


# Backward-compatible entrypoint used by some ops/guardian callers.
def check_economy_invariants(workdir: str) -> Dict[str, Any]:
    return check_workdir(workdir)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    rep = check_workdir(args.workdir)
    txt = json.dumps(rep, indent=2, sort_keys=True, ensure_ascii=False)
    if args.out:
        guard_repo_write(Path(args.out)).write_text(txt + "\n", encoding="utf-8")
    else:
        print(txt)

    return 0 if rep.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
