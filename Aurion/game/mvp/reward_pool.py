"""reward_pool.py — P2E Reward Pool

Connects Studio revenue to in-game season rewards.

Flow:
  1. Studio processes a payment → calls add_studio_revenue(amount_usd, order_id)
  2. A configurable % of each payment goes into the reward pool (default 20%)
  3. At season end → distribute_season_rewards() reads p2e_payout_snapshot
     and produces a payout_list.json with real USD amounts per player/alliance
  4. Operator processes payouts manually (PayPal/Wise) or semi-auto via webhook

Files written (all under workdir/ops/reward_pool/):
  pool_state.json       — running total, contribution history
  payout_list_<sid>.json — season payout list (USD per winner)
  payout_log.jsonl      — immutable append-only audit trail

This file has NO dependency on external payment providers.
It is the source-of-truth for what is owed to players.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

DEFAULT_POOL_SHARE = 0.20       # 20% of each Studio order goes to reward pool
DEFAULT_POOL_CAP_USD = 5000.0   # Safety cap: pool never exceeds this per season
MIN_PAYOUT_USD = 1.0            # Minimum payout per player (skip below this)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _pool_dir(workdir: str) -> Path:
    p = Path(workdir) / "ops" / "reward_pool"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _pool_state_path(workdir: str) -> Path:
    return _pool_dir(workdir) / "pool_state.json"


def _load_pool_state(workdir: str) -> Dict[str, Any]:
    p = _pool_state_path(workdir)
    if not p.exists():
        return {"schema": "reward_pool_v1", "balance_usd": 0.0, "total_contributed_usd": 0.0, "contributions": []}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {"schema": "reward_pool_v1", "balance_usd": 0.0, "total_contributed_usd": 0.0, "contributions": []}


def _save_pool_state(workdir: str, state: Dict[str, Any]) -> None:
    p = _pool_state_path(workdir)
    tmp = str(p) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(canonical_dumps(state))
    os.replace(tmp, str(p))


def _append_pool_log(workdir: str, rec: Dict[str, Any]) -> None:
    p = _pool_dir(workdir) / "payout_log.jsonl"
    with open(str(p), "a", encoding="utf-8") as f:
        f.write(canonical_dumps(rec) + "\n")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def add_studio_revenue(
    workdir: str,
    *,
    amount_usd: float,
    order_id: str,
    pool_share: float = DEFAULT_POOL_SHARE,
    cap_usd: float = DEFAULT_POOL_CAP_USD,
) -> Dict[str, Any]:
    """Record a Studio payment and add pool_share% to the reward pool.

    Called by studio/http_api.py after a confirmed Stripe payment.

    Returns:
        {"contributed_usd": float, "pool_balance_usd": float, "order_id": str}
    """
    amount_usd = max(0.0, float(amount_usd))
    contribution = round(amount_usd * float(pool_share), 4)

    state = _load_pool_state(workdir)
    current_balance = float(state.get("balance_usd") or 0.0)

    # Apply cap
    space_left = max(0.0, float(cap_usd) - current_balance)
    contribution = min(contribution, space_left)

    new_balance = round(current_balance + contribution, 4)
    total = round(float(state.get("total_contributed_usd") or 0.0) + contribution, 4)

    contributions = list(state.get("contributions") or [])
    contributions.append({
        "order_id": str(order_id),
        "gross_usd": round(amount_usd, 4),
        "contributed_usd": round(contribution, 4),
        "pool_share": round(float(pool_share), 4),
    })

    state["balance_usd"] = new_balance
    state["total_contributed_usd"] = total
    state["contributions"] = contributions
    _save_pool_state(workdir, state)

    rec = {
        "type": "STUDIO_REVENUE",
        "order_id": str(order_id),
        "gross_usd": round(amount_usd, 4),
        "contributed_usd": round(contribution, 4),
        "pool_balance_usd": new_balance,
    }
    _append_pool_log(workdir, rec)

    return {
        "contributed_usd": round(contribution, 4),
        "pool_balance_usd": new_balance,
        "order_id": str(order_id),
    }


def ingest_studio_revenue_outbox(workdir: str) -> int:
    """Consume the Studio revenue outbox (P1.1) idempotently and apply each NEW order to the pool.

    Studio emits StudioRevenueEvents (studio/revenue_outbox.py) instead of importing Game directly.
    This is the Game-side reader: each order_id is applied at most once (tracked in pool state).
    Returns the number of newly-applied events.
    """
    outbox = Path(workdir) / "reward_pool" / "studio_revenue_outbox.jsonl"
    if not outbox.exists():
        return 0
    state = _load_pool_state(workdir)
    applied = set(str(x) for x in (state.get("applied_revenue_order_ids") or []))
    new_count = 0
    lines: list[str] = []
    try:
        lines = outbox.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        _ = e
        return 0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        ev = None
        try:
            ev = json.loads(line)
        except (ValueError, TypeError) as e:
            _ = e
        if not isinstance(ev, dict):
            continue
        oid = str(ev.get("order_id") or "")
        if not oid or oid in applied:
            continue
        ok = True
        try:
            add_studio_revenue(workdir, amount_usd=float(ev.get("amount_usd") or 0.0), order_id=oid)
        except (OSError, ValueError, TypeError, KeyError) as e:
            _ = e
            ok = False
        if not ok:
            continue
        applied.add(oid)
        new_count += 1
    if new_count:
        # Re-load (add_studio_revenue saved its own changes) and persist the applied set.
        state = _load_pool_state(workdir)
        state["applied_revenue_order_ids"] = sorted(applied)
        _save_pool_state(workdir, state)
    return new_count


def get_pool_balance(workdir: str) -> float:
    """Return current reward pool balance in USD (ingests any pending Studio revenue first)."""
    try:
        ingest_studio_revenue_outbox(workdir)
    except (OSError, ValueError, TypeError, KeyError) as e:
        _ = e
    state = _load_pool_state(workdir)
    return float(state.get("balance_usd") or 0.0)


def distribute_season_rewards(
    workdir: str,
    *,
    season_id: str,
    p2e_snapshot_path: Optional[str] = None,
    min_payout_usd: float = MIN_PAYOUT_USD,
) -> Dict[str, Any]:
    """Compute USD payout list from current pool balance + P2E snapshot.

    The P2E snapshot (p2e_payout_snapshot_v1.json) contains `allocations`
    with relative unit weights. This function converts units → real USD.

    Returns payout_list and writes ops/reward_pool/payout_list_<season_id>.json

    The payout list is for operator review — actual money transfer is manual
    (PayPal / Wise) until automated payout is wired.
    """
    state = _load_pool_state(workdir)
    pool_usd = float(state.get("balance_usd") or 0.0)

    if pool_usd <= 0.0:
        return {
            "ok": False,
            "reason": "pool_empty",
            "pool_balance_usd": 0.0,
            "payouts": [],
        }

    # Load P2E snapshot
    if p2e_snapshot_path is None:
        p2e_snapshot_path = str(
            Path(workdir) / "ops" / f"p2e_payout_snapshot_{season_id}_v1.json"
        )

    if not Path(p2e_snapshot_path).exists():
        return {
            "ok": False,
            "reason": "p2e_snapshot_missing",
            "path": p2e_snapshot_path,
            "pool_balance_usd": pool_usd,
            "payouts": [],
        }

    try:
        snapshot = json.loads(Path(p2e_snapshot_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return {"ok": False, "reason": "p2e_snapshot_parse_error", "payouts": []}

    allocations: List[Dict[str, Any]] = snapshot.get("allocations") or []
    if not allocations:
        return {"ok": False, "reason": "no_allocations", "payouts": []}

    # Calculate total units
    total_units = sum(int(a.get("units") or 0) for a in allocations)
    if total_units <= 0:
        return {"ok": False, "reason": "zero_total_units", "payouts": []}

    # Convert units → USD
    payouts: List[Dict[str, Any]] = []
    distributed_usd = 0.0

    for alloc in allocations:
        units = int(alloc.get("units") or 0)
        if units <= 0:
            continue
        usd_amount = round(pool_usd * (units / total_units), 2)
        if usd_amount < min_payout_usd:
            continue
        payouts.append({
            "kind": str(alloc.get("kind") or ""),
            "key": str(alloc.get("key") or ""),
            "reason": str(alloc.get("reason") or ""),
            "units": units,
            "usd_amount": usd_amount,
            "status": "PENDING",   # operator marks PAID after transfer
        })
        distributed_usd += usd_amount

    # Write payout list
    payout_doc = {
        "schema": "reward_pool_payout_v1",
        "season_id": season_id,
        "pool_balance_usd": round(pool_usd, 4),
        "distributed_usd": round(distributed_usd, 4),
        "total_units": total_units,
        "payouts": payouts,
        "instructions": (
            "Transfer USD to each 'key' (player_id or alliance tag) via PayPal/Wise. "
            "Update status to PAID after each transfer. "
            "This file is your operator checklist."
        ),
    }
    out_path = _pool_dir(workdir) / f"payout_list_{season_id}.json"
    tmp = str(out_path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(canonical_dumps(payout_doc))
    os.replace(tmp, str(out_path))

    # Deduct distributed amount from pool balance
    new_balance = round(pool_usd - distributed_usd, 4)
    state["balance_usd"] = max(0.0, new_balance)
    _save_pool_state(workdir, state)

    _append_pool_log(workdir, {
        "type": "SEASON_DISTRIBUTION",
        "season_id": season_id,
        "pool_usd": round(pool_usd, 4),
        "distributed_usd": round(distributed_usd, 4),
        "payout_count": len(payouts),
    })

    return {
        "ok": True,
        "season_id": season_id,
        "pool_balance_usd": round(pool_usd, 4),
        "distributed_usd": round(distributed_usd, 4),
        "payout_count": len(payouts),
        "payout_list_path": str(out_path),
        "payouts": payouts,
    }


def mark_payout_paid(
    workdir: str,
    *,
    season_id: str,
    key: str,
    transfer_ref: str = "",
) -> Dict[str, Any]:
    """Mark a payout entry as PAID (after operator completes the transfer).

    Call this after you've sent the money via PayPal/Wise.
    """
    out_path = _pool_dir(workdir) / f"payout_list_{season_id}.json"
    if not out_path.exists():
        return {"ok": False, "reason": "payout_list_not_found"}

    doc = json.loads(out_path.read_text(encoding="utf-8"))
    payouts = doc.get("payouts") or []
    updated = 0
    for p in payouts:
        if str(p.get("key") or "") == str(key):
            p["status"] = "PAID"
            if transfer_ref:
                p["transfer_ref"] = str(transfer_ref)
            updated += 1

    if updated == 0:
        return {"ok": False, "reason": "key_not_found", "key": key}

    doc["payouts"] = payouts
    tmp = str(out_path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(canonical_dumps(doc))
    os.replace(tmp, str(out_path))

    _append_pool_log(workdir, {
        "type": "PAYOUT_MARKED_PAID",
        "season_id": season_id,
        "key": str(key),
        "transfer_ref": str(transfer_ref),
    })

    return {"ok": True, "season_id": season_id, "key": key, "updated": updated}
