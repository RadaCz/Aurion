from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Any, Tuple

from aurion_core.canonical_json import canonical_dumps


@dataclass
class MarketError(Exception):
    code: str
    detail: str = ""


ALLOWED_KEYS = {"wood", "clay", "iron", "food", "crop"}


def _load_json(p: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            return obj if isinstance(obj, dict) else dict(default)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        pass
    return dict(default)


def _save_json(p: Path, obj: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(canonical_dumps(obj), encoding="utf-8")
    tmp.replace(p)


def _norm_res(d: Dict[str, Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for k, v in d.items():
        kk = str(k)
        if kk not in ALLOWED_KEYS:
            continue
        try:
            iv = int(v)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            continue
        if iv <= 0:
            continue
        out["food" if kk == "crop" else kk] = int(iv)
    return out


def create_offer(workdir: str, player_id: str, give: Dict[str, Any], get: Dict[str, Any], tick: int, *, cap_offers_per_player: int = 5) -> str:
    pid = str(player_id or "").strip()
    if not pid:
        raise MarketError("missing_player_id")
    g = _norm_res(give or {})
    h = _norm_res(get or {})
    if not g or not h:
        raise MarketError("missing_give_or_get")

    wd = Path(workdir)
    mp = wd / "market.json"
    doc = _load_json(mp, {"schema": "market_v0", "seq": 1, "offers": {}})
    offers = doc.get("offers")
    if not isinstance(offers, dict):
        offers = {}
        doc["offers"] = offers

    # cap open offers per player
    open_cnt = 0
    for off in offers.values():
        if isinstance(off, dict) and str(off.get("creator_id") or "") == pid and str(off.get("status") or "") == "OPEN":
            open_cnt += 1
    if open_cnt >= int(cap_offers_per_player):
        raise MarketError("offer_cap_reached")

    seq = int(doc.get("seq") or 1)
    oid = f"of_{seq:06d}"
    doc["seq"] = seq + 1
    offers[oid] = {"creator_id": pid, "give": g, "get": h, "status": "OPEN", "created_tick": int(tick)}
    _save_json(mp, doc)
    return oid


def _find_village_for_player(vmap: Dict[str, Any], pid: str) -> str:
    for vid, vv in vmap.items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid:
            return str(vid)
    return ""


def _has(res: Dict[str, Any], need: Dict[str, int]) -> bool:
    for k, v in need.items():
        try:
            if int(res.get(k) or 0) < int(v):
                return False
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            return False
    return True


def _apply(res: Dict[str, Any], delta: Dict[str, int], sign: int) -> None:
    for k, v in delta.items():
        try:
            res[k] = int(res.get(k) or 0) + int(sign) * int(v)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            pass


def accept_offer(workdir: str, player_id: str, offer_id: str, tick: int) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    pid = str(player_id or "").strip()
    oid = str(offer_id or "").strip()
    if not pid:
        raise MarketError("missing_player_id")
    if not oid:
        raise MarketError("missing_offer_id")

    wd = Path(workdir)
    mp = wd / "market.json"
    vp = wd / "villages.json"

    doc = _load_json(mp, {"schema": "market_v0", "seq": 1, "offers": {}})
    offers = doc.get("offers")
    if not isinstance(offers, dict):
        raise MarketError("bad_market")
    off = offers.get(oid)
    if not isinstance(off, dict) or str(off.get("status") or "") != "OPEN":
        raise MarketError("offer_not_open")
    creator = str(off.get("creator_id") or "").strip()
    if creator == pid:
        raise MarketError("cannot_accept_own_offer")

    vdoc = _load_json(vp, {"schema": "villages_v0", "villages": {}})
    vmap = vdoc.get("villages")
    if not isinstance(vmap, dict):
        raise MarketError("bad_villages")

    v_a = _find_village_for_player(vmap, creator)
    v_b = _find_village_for_player(vmap, pid)
    if not v_a or not v_b:
        raise MarketError("missing_village")
    va = vmap.get(v_a)
    vb = vmap.get(v_b)
    if not isinstance(va, dict) or not isinstance(vb, dict):
        raise MarketError("missing_village")
    ra = va.get("resources") if isinstance(va.get("resources"), dict) else {}
    rb = vb.get("resources") if isinstance(vb.get("resources"), dict) else {}

    give = _norm_res(off.get("give") if isinstance(off.get("give"), dict) else {})
    get = _norm_res(off.get("get") if isinstance(off.get("get"), dict) else {})

    if not _has(ra, give):
        raise MarketError("creator_insufficient")
    if not _has(rb, get):
        raise MarketError("acceptor_insufficient")

    before = {"creator": dict(ra), "acceptor": dict(rb)}

    _apply(ra, give, -1)
    _apply(rb, give, +1)
    _apply(rb, get, -1)
    _apply(ra, get, +1)

    va["resources"] = ra
    vb["resources"] = rb
    vmap[v_a] = va
    vmap[v_b] = vb
    vdoc["villages"] = vmap

    off["status"] = "TAKEN"
    off["taken_by"] = pid
    off["taken_tick"] = int(tick)
    offers[oid] = off
    doc["offers"] = offers

    # write villages first then market (best effort)
    _save_json(vp, vdoc)
    _save_json(mp, doc)

    after = {"creator": dict(ra), "acceptor": dict(rb)}
    return before, after
