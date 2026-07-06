from __future__ import annotations

from pathlib import Path

import pytest

from studio.order_lifecycle import mark_stage
from tools.ops_outbox_proof import export_ops_outbox_proof


@pytest.mark.t0
def test_ops_outbox_includes_studio_lifecycle_events_v1(tmp_path: Path) -> None:
    """Studio lifecycle stages must surface through ops outbox (read-only)."""

    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    # Emit a deterministic lifecycle stage change.
    rec = mark_stage(workdir=str(work_root), order_id="o_1", stage="CREATED")
    assert rec["stage"] == "CREATED"

    # Must create work_root/events.jsonl with an ORDER_CREATED event.
    events_path = work_root / "events.jsonl"
    assert events_path.exists()
    txt = events_path.read_text(encoding="utf-8")
    assert "\"type\":\"ORDER_CREATED\"" in txt

    # Outbox proof must include that event (allowed prefix ORDER_).
    export_ops_outbox_proof(work_root=work_root)
    proof_path = work_root / "reports" / "ops_outbox_proof.json"
    proof = proof_path.read_text(encoding="utf-8")
    assert "\"schema\":\"ops_outbox_proof_v1\"" in proof
    assert "\"ok\":true" in proof
    assert "ORDER_CREATED" in proof
