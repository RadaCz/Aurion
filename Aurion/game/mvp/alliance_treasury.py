from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Mapping


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, doc: Any) -> None:
    from aurion_core.canonical_json import canonical_dumps
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8", newline="\n")


def credit_alliance_treasury(
    *,
    workdir: str,
    tag: str,
    amount: Mapping[str, int],
    tick: int,
    tx_id: str,
    reason: str,
    max_treasury_per_resource: int = 0,
) -> Dict[str, Any]:
    """Credit alliance treasury resources (SSOT receiver).

    Contract:
      - Deterministic: sorted iteration, no wall-clock.
      - Fail-closed: if alliances.json is malformed, raise.
      - Idempotent per (tag, tx_id) via per-alliance journal.
    """
    wd = Path(workdir)
    ap = wd / "alliances.json"
    doc = _read_json(ap, {"schema": "alliances_v0", "alliances": {}, "member_of": {}, "roles": {}})
    if not isinstance(doc, dict):
        raise AssertionError("ALLIANCES_JSON_NOT_OBJECT")
    amap = doc.get("alliances")
    if not isinstance(amap, dict):
        raise AssertionError("ALLIANCES_JSON_MISSING_ALLIANCES")
    a = amap.get(tag)
    if not isinstance(a, dict):
        # In WORLD rules, unknown alliance tag should not silently create state.
        raise AssertionError("ALLIANCE_TREASURY_UNKNOWN_TAG")

    tj = a.get("treasury_journal")
    if not isinstance(tj, dict):
        tj = {}
    if str(tx_id) in tj:
        return {"ok": True, "idempotent": True}

    tre = a.get("treasury")
    if not isinstance(tre, dict):
        tre = {}
    overflow: Dict[str, int] = {}
    for k in sorted(amount.keys()):
        v = int(amount[k])
        if v < 0:
            raise AssertionError("ALLIANCE_TREASURY_NEGATIVE_CREDIT")
        new_v = int(tre.get(k) or 0) + int(v)
        cap = int(max_treasury_per_resource or 0)
        if cap > 0 and new_v > cap:
            overflow[k] = int(new_v) - int(cap)
            new_v = int(cap)
        tre[k] = int(new_v)

    tj[str(tx_id)] = {
        "tick": int(tick),
        "reason": str(reason),
        "amount": {k: int(amount[k]) for k in sorted(amount.keys())},
        "overflow": {k: int(v) for k, v in sorted(overflow.items())},
    }
    a["treasury"] = tre
    a["treasury_journal"] = tj
    amap[tag] = a
    doc["alliances"] = amap
    _write_json_atomic(ap, doc)

    excess_sunk_total = sum(int(v) for _k, v in sorted(overflow.items()))
    return {"ok": True, "idempotent": False, "overflow": overflow, "excess_sunk_total": int(excess_sunk_total)}


def spend_alliance_treasury(
    *,
    workdir: str,
    tag: str,
    amount: Mapping[str, int],
    tick: int,
    tx_id: str,
    reason: str,
) -> Dict[str, Any]:
    """Spend (debit) alliance treasury resources.

    Contract:
      - Deterministic: sorted iteration, no wall-clock.
      - Fail-closed: unknown alliance tag raises.
      - Idempotent per (tag, tx_id) via per-alliance journal.
      - Never allows negative balances.

    Note: This function only mutates alliances.json treasury; any payout to players/villages
    must be applied by the caller (typically tick_runner) to keep causality explicit.
    """
    wd = Path(workdir)
    ap = wd / "alliances.json"
    doc = _read_json(ap, {"schema": "alliances_v0", "alliances": {}, "member_of": {}, "roles": {}})
    if not isinstance(doc, dict):
        raise AssertionError("ALLIANCES_JSON_NOT_OBJECT")
    amap = doc.get("alliances")
    if not isinstance(amap, dict):
        raise AssertionError("ALLIANCES_JSON_MISSING_ALLIANCES")
    a = amap.get(tag)
    if not isinstance(a, dict):
        raise AssertionError("ALLIANCE_TREASURY_UNKNOWN_TAG")

    tj = a.get("treasury_journal")
    if not isinstance(tj, dict):
        tj = {}
    if str(tx_id) in tj:
        return {"ok": True, "idempotent": True}

    tre = a.get("treasury")
    if not isinstance(tre, dict):
        tre = {}

    # Validate spend amounts.
    for k in sorted(amount.keys()):
        v = int(amount[k])
        if v < 0:
            raise AssertionError("ALLIANCE_TREASURY_NEGATIVE_SPEND")

    # Enforce balances.
    for k in sorted(amount.keys()):
        need = int(amount[k])
        have = int(tre.get(k) or 0)
        if need > have:
            raise AssertionError("ALLIANCE_TREASURY_INSUFFICIENT_FUNDS")

    for k in sorted(amount.keys()):
        need = int(amount[k])
        tre[k] = int(tre.get(k) or 0) - need

    tj[str(tx_id)] = {
        "tick": int(tick),
        "reason": str(reason),
        "amount": {k: int(amount[k]) for k in sorted(amount.keys())},
        "direction": "debit",
    }
    a["treasury"] = tre
    a["treasury_journal"] = tj
    amap[tag] = a
    doc["alliances"] = amap
    _write_json_atomic(ap, doc)

    return {"ok": True, "idempotent": False}


def _ensure_dict(v: Any) -> Dict[str, Any]:
    return v if isinstance(v, dict) else {}


def enforce_and_record_treasury_spend_caps(
    *,
    workdir: str,
    tag: str,
    actor_id: str,
    spend_value: int,
    season_id: str,
    day_id: str,
    per_day_cap: int,
    per_season_cap: int,
) -> Dict[str, Any]:
    """Enforce per-day/per-season treasury spend caps and record usage (SSOT).

    State location:
      alliances.json -> alliances[tag].treasury_spend_usage = {
         "per_season": {"S1": {"p1": 123, ...}},
         "per_day": {"0": {"p1": 7, ...}},
      }

    Contract:
      - Deterministic: sorted iteration.
      - Fail-closed: malformed alliances.json raises.
      - Idempotence: handled by the caller's tx_id journal on spend itself.
    """
    if int(spend_value) < 0:
        raise AssertionError("TREASURY_SPEND_VALUE_NEGATIVE")

    wd = Path(workdir)
    ap = wd / "alliances.json"
    doc = _read_json(ap, {"schema": "alliances_v0", "alliances": {}, "member_of": {}})
    if not isinstance(doc, dict):
        raise AssertionError("ALLIANCES_JSON_NOT_OBJECT")
    amap = doc.get("alliances")
    if not isinstance(amap, dict):
        raise AssertionError("ALLIANCES_JSON_MISSING_ALLIANCES")
    a = amap.get(tag)
    if not isinstance(a, dict):
        raise AssertionError("ALLIANCE_TREASURY_UNKNOWN_TAG")

    usage = _ensure_dict(a.get("treasury_spend_usage"))
    ps = _ensure_dict(usage.get("per_season"))
    pd = _ensure_dict(usage.get("per_day"))

    pid = str(actor_id)
    sid = str(season_id)
    did = str(day_id)

    ps_rec = _ensure_dict(ps.get(sid))
    pd_rec = _ensure_dict(pd.get(did))

    used_season = int(ps_rec.get(pid) or 0)
    used_day = int(pd_rec.get(pid) or 0)

    if int(per_season_cap) > 0 and int(used_season) + int(spend_value) > int(per_season_cap):
        raise AssertionError("ALLIANCE_TREASURY_SPEND_CAP_EXCEEDED_SEASON")
    if int(per_day_cap) > 0 and int(used_day) + int(spend_value) > int(per_day_cap):
        raise AssertionError("ALLIANCE_TREASURY_SPEND_CAP_EXCEEDED_DAY")

    ps_rec[pid] = int(used_season) + int(spend_value)
    pd_rec[pid] = int(used_day) + int(spend_value)
    ps[sid] = ps_rec
    pd[did] = pd_rec
    usage["per_season"] = ps
    usage["per_day"] = pd
    a["treasury_spend_usage"] = usage
    amap[tag] = a
    doc["alliances"] = amap
    _write_json_atomic(ap, doc)

    return {
        "ok": True,
        "season_id": sid,
        "day_id": did,
        "actor_id": pid,
        "used_season": int(ps_rec[pid]),
        "used_day": int(pd_rec[pid]),
        "per_season_cap": int(per_season_cap),
        "per_day_cap": int(per_day_cap),
    }
