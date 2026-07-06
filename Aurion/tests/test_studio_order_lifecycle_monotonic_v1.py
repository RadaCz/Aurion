from __future__ import annotations

import json
from pathlib import Path


def test_studio_order_lifecycle_monotonic_v1(tmp_path: Path) -> None:
    """orders_status.json must move monotonic and never regress."""

    from studio.order_lifecycle import get_stage, mark_stage

    work_root = tmp_path / "work"
    order_id = "ord_test_001"

    assert get_stage(workdir=work_root, order_id=order_id) in (None, "")

    mark_stage(workdir=work_root, order_id=order_id, stage="CREATED")
    assert get_stage(workdir=work_root, order_id=order_id) == "CREATED"

    mark_stage(workdir=work_root, order_id=order_id, stage="PAID")
    assert get_stage(workdir=work_root, order_id=order_id) == "PAID"

    # Regression attempt: must not move backwards.
    mark_stage(workdir=work_root, order_id=order_id, stage="CREATED")
    assert get_stage(workdir=work_root, order_id=order_id) == "PAID"

    # Verify persisted state is deterministic and contains required keys.
    p = work_root / ".aurion" / "status" / "orders_status.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    assert isinstance(obj, dict)
    rec = obj.get(order_id)
    assert isinstance(rec, dict)
    assert rec.get("stage") == "PAID"
