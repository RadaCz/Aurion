"""Studio revenue outbox decoupling (P1.1).

Studio emits StudioRevenueEvents (no Game import); Game ingests them idempotently when the reward
pool is read. This verifies the behavior is preserved (a payment still contributes to the pool) and
that re-ingesting the same order does NOT double-count.
"""

from __future__ import annotations

from pathlib import Path

from studio.revenue_outbox import emit_studio_revenue
from game.mvp.reward_pool import get_pool_balance, ingest_studio_revenue_outbox, DEFAULT_POOL_SHARE


def test_emit_then_lazy_ingest_contributes_to_pool(tmp_path: Path):
    wd = str(tmp_path)
    assert get_pool_balance(wd) == 0.0
    emit_studio_revenue(wd, order_id="o1", amount_usd=100.0)
    # Lazy ingest on read: balance reflects pool_share of the payment.
    bal = get_pool_balance(wd)
    assert bal == round(100.0 * float(DEFAULT_POOL_SHARE), 4), bal


def test_ingest_is_idempotent_per_order(tmp_path: Path):
    wd = str(tmp_path)
    emit_studio_revenue(wd, order_id="dup", amount_usd=50.0)
    emit_studio_revenue(wd, order_id="dup", amount_usd=50.0)  # same order emitted twice
    applied = ingest_studio_revenue_outbox(wd)
    assert applied == 1, "the same order_id must be applied at most once"
    bal1 = get_pool_balance(wd)
    # Re-ingest (e.g. another read) must not add anything more.
    assert ingest_studio_revenue_outbox(wd) == 0
    assert get_pool_balance(wd) == bal1


def test_multiple_orders_all_apply(tmp_path: Path):
    wd = str(tmp_path)
    emit_studio_revenue(wd, order_id="a", amount_usd=10.0)
    emit_studio_revenue(wd, order_id="b", amount_usd=20.0)
    assert ingest_studio_revenue_outbox(wd) == 2
    expected = round((10.0 + 20.0) * float(DEFAULT_POOL_SHARE), 4)
    assert get_pool_balance(wd) == expected
