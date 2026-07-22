"""NPC trader offer for the first market loop (Phase D second loop).

Deterministic fixed-rate NPC trade — no player order book, no wall-clock, integer-only.
The NPC posts an OPEN offer; the player accepts it for MARKET_ACCEPTED quest progress.

Pure suggestion helpers + ensure_npc_trader_offer (workdir IO, called from quick routes only).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps

NPC_TRADER_ID = "npc_trader"
NPC_VILLAGE_ID = "v_npc_trader"


def npc_trade_rates(*, world_seed: int = 1) -> Tuple[Dict[str, int], Dict[str, int]]:
    """NPC gives clay, wants wood — deterministic from seed (currently fixed MVP rate)."""
    _ = int(world_seed)
    return {"clay": 30}, {"wood": 50}


def suggest_player_create_offer(resources: Dict[str, Any]) -> Optional[Tuple[Dict[str, int], Dict[str, int]]]:
    """Affordable create-offer for MARKET_CREATED quest: sell wood, buy clay."""
    res = resources if isinstance(resources, dict) else {}
    wood = int(res.get("wood") or 0)
    if wood < 20:
        return None
    give_w = min(50, max(20, wood // 4))
    get_c = max(10, (give_w * 3) // 5)
    return {"wood": int(give_w)}, {"clay": int(get_c)}


def find_npc_open_offer(market_doc: Dict[str, Any], *, current_tick: Optional[int] = None) -> Optional[str]:
    offers = market_doc.get("offers") if isinstance(market_doc, dict) else None
    if not isinstance(offers, dict):
        return None
    npc_give, npc_want = npc_trade_rates()
    for oid, off in sorted(offers.items(), key=lambda kv: str(kv[0])):
        if not isinstance(off, dict):
            continue
        if str(off.get("creator_id") or "") != NPC_TRADER_ID:
            continue
        if str(off.get("status") or "") != "OPEN":
            continue
        # CONTRACT art.9 (2026-07-17): an offer whose TTL has passed keeps
        # status OPEN until an accept touches it — treating it as reusable
        # meant ensure_npc_trader_offer never re-seeded after tick
        # `expires_tick` and the market showed a dead offer forever.
        if current_tick is not None:
            try:
                exp = int(off.get("expires_tick") or 0)
            except (TypeError, ValueError):
                exp = 0
            if exp > 0 and int(current_tick) >= exp:
                continue
        if dict(off.get("give") or {}) == npc_give and dict(off.get("get") or {}) == npc_want:
            return str(oid)
    return None


def _read_json(path: Path, default: dict) -> dict:
    if not path.is_file():
        return dict(default)
    obj = json.loads(path.read_text(encoding="utf-8"))
    return obj if isinstance(obj, dict) else dict(default)


def _write_json_atomic(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(canonical_dumps(doc) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


def ensure_npc_trader_offer(workdir: str, *, world_seed: int = 1) -> str:
    """Ensure NPC village + player record + OPEN (non-expired) trader offer.

    Self-healing + tick-safe (CONTRACT art.9, 2026-07-17): runs under the
    per-workdir lock so its villages/players writes cannot be clobbered by
    an in-flight tick's end-of-tick persist (on the live launcher that race
    silently erased v_npc_trader and every accept died with
    missing_village). The trader records are upserted on EVERY call — even
    when an open offer already exists — so whatever clobbered them heals on
    the next ensure. Expired offers are not reusable (see
    find_npc_open_offer), so the tutorial trade re-seeds after its TTL.

    Returns offer_id.
    """
    from game.persistence.workdir_persistence_v1 import get_workdir_lock

    wd = Path(str(workdir))
    give, want = npc_trade_rates(world_seed=int(world_seed))

    with get_workdir_lock(str(workdir)):
        world = _read_json(wd / "world.json", {})
        try:
            current_tick = int((world.get("tick") or 0) if isinstance(world, dict) else 0)
        except (TypeError, ValueError):
            current_tick = 0

        vpath = wd / "villages.json"
        vdoc = _read_json(vpath, {"schema": "villages_v0", "villages": {}})
        vm = vdoc.setdefault("villages", {})
        if not isinstance(vm, dict):
            vm = {}
            vdoc["villages"] = vm
        records_dirty = False
        if NPC_VILLAGE_ID not in vm:
            vm[NPC_VILLAGE_ID] = {
                "owner_id": NPC_TRADER_ID,
                "x": 99,
                "y": 99,
                "resources": {"wood": 500, "clay": 500, "iron": 200, "food": 200},
                # market:1 -- the NPC trader posts through the same create_offer
                # gate a real player does (Village Depth Wave 1, 2026-07-12); the
                # tutorial's whole point is a market interaction that always works.
                "buildings": {"hq": 1, "market": 1},
            }
            records_dirty = True
        else:
            vrec = vm[NPC_VILLAGE_ID]
            if isinstance(vrec, dict):
                res = vrec.get("resources")
                if not isinstance(res, dict):
                    res = {}
                    vrec["resources"] = res
                for k, v in give.items():
                    if int(res.get(k) or 0) < int(v) + 100:
                        res[k] = int(v) + 100
                        records_dirty = True
                if int((vrec.get("buildings") or {}).get("market") or 0) < 1:
                    vrec.setdefault("buildings", {})["market"] = 1
                    records_dirty = True

        ppath = wd / "players.json"
        pdoc = _read_json(ppath, {"schema": "players_v0", "players": {}})
        pm = pdoc.setdefault("players", {})
        if isinstance(pm, dict) and NPC_TRADER_ID not in pm:
            pm[NPC_TRADER_ID] = {"village_id": NPC_VILLAGE_ID}
            records_dirty = True

        if records_dirty:
            _write_json_atomic(vpath, vdoc)
            _write_json_atomic(ppath, pdoc)

        mpath = wd / "market.json"
        mdoc = _read_json(mpath, {"schema": "market_v0", "schema_version": 1, "seq": 1, "offers": {}})
        existing = find_npc_open_offer(mdoc, current_tick=current_tick)
        if existing:
            return existing

        # C1 (launch outage 2026-07-22): a TTL-expired offer keeps status OPEN
        # until an accept touches it (lazy expiry — see find_npc_open_offer), but
        # market.create_offer's cap counts EVERY status=="OPEN" offer. So across TTL
        # cycles the trader's own stale offers pile up to max_offers_per_player and
        # every re-seed dies offer_cap_reached (it took beta/start down on each POST).
        # Reap the trader's OWN TTL-expired offers first — same transition the market
        # maintenance sweep uses (status EXPIRED + expired_tick, drop lock fields) —
        # so it never holds more than one live offer. Idempotent: only its own OPEN
        # offers past expires_tick are touched; nothing is minted or burned here.
        offers = mdoc.get("offers") if isinstance(mdoc.get("offers"), dict) else {}
        reaped = False
        for _oid in sorted(offers.keys(), key=str):
            _off = offers.get(_oid)
            if not isinstance(_off, dict):
                continue
            if str(_off.get("creator_id") or "") != NPC_TRADER_ID:
                continue
            if str(_off.get("status") or "") not in ("OPEN", "LOCKED"):
                continue
            try:
                _exp = int(_off.get("expires_tick") or 0)
            except (TypeError, ValueError):
                _exp = 0
            if _exp > 0 and int(current_tick) >= _exp:
                _off["status"] = "EXPIRED"
                _off["expired_tick"] = int(current_tick)
                for _k in ("locked_by", "locked_tick", "client_tx_id"):
                    _off.pop(_k, None)
                reaped = True
        if reaped:
            _write_json_atomic(mpath, mdoc)

        from game.mvp.market import create_offer

        created = create_offer(str(wd), player_id=NPC_TRADER_ID, give=give, get=want)
        return str(created["offer_id"])
