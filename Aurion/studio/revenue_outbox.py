"""Studio revenue outbox (P1.1 — layer boundary).

Studio must NOT import Game. Instead of calling game.mvp.reward_pool.add_studio_revenue directly,
the Studio payment path EMITS a StudioRevenueEvent into a Studio-owned outbox. The Game side
(game.mvp.reward_pool.ingest_studio_revenue_outbox) consumes it lazily and idempotently when the
reward pool is read. This inverts the dependency: Studio writes data; Game reads it.

The outbox lives under <workdir>/reward_pool/ (same workdir the reward pool already uses), so the
net effect — a Studio payment contributes to the reward pool — is preserved, but the import-time
coupling is gone.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def _outbox_path(workdir: str) -> Path:
    return Path(workdir) / "reward_pool" / "studio_revenue_outbox.jsonl"


def emit_studio_revenue(workdir: str, *, order_id: str, amount_usd: float) -> Dict[str, Any]:
    """Append a StudioRevenueEvent to the outbox. No Game import; idempotency is the reader's job
    (keyed by order_id). Returns the emitted record."""
    amt = 0.0
    try:
        amt = max(0.0, float(amount_usd))
    except (TypeError, ValueError) as e:
        _ = e
    rec: Dict[str, Any] = {
        "schema": "studio_revenue_event_v1",
        "order_id": str(order_id),
        "amount_usd": round(amt, 4),
    }
    out = _outbox_path(workdir)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")
    return rec
