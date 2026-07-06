"""Backlog processing.

Concept:
..."""

from __future__ import annotations

from typing import Dict, Any, List, Optional

from .api import list_orders
from .e2e import run_e2e


def process_backlog(
    workdir: str,
    *,
    limit: Optional[int] = None,
    auto_payment: bool = False,
) -> List[Dict[str, Any]]:
    """Process all orders deterministically.

    - Stable order: lexicographic order_id.
    - Each order runs through run_e2e (idempotent by design).
    """
    results: List[Dict[str, Any]] = []
    orders = list_orders(workdir)  # returns a list of dicts
    order_ids = sorted([o.get("order_id") for o in orders if o.get("order_id")])
    for oid in order_ids:
        results.append(run_e2e(workdir, order_id=oid, auto_payment=auto_payment))
        if limit is not None and len(results) >= limit:
            break
    return results
