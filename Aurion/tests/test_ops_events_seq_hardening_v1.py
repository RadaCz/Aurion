import json
from pathlib import Path

import pytest


@pytest.mark.t0
def test_studio_ops_events_seq_advances_from_max_seq_even_with_garbage_lines(tmp_path: Path) -> None:
    """Paranoid hardening: next seq must be max(seq)+1 even if file tail is garbage."""

    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    events_path = work_root / "events.jsonl"
    events_path.write_text(
        "{\"schema\":\"ops_event_v1\",\"seq\":100,\"type\":\"ORDER_CREATED\",\"order_id\":\"o0\",\"stage\":\"CREATED\"}\n"
        "this is not json\n",
        encoding="utf-8",
    )

    from studio.order_lifecycle import mark_stage

    mark_stage(workdir=str(work_root), order_id="o1", stage="CREATED")

    lines = [ln for ln in events_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    objs = []
    for ln in lines:
        try:
            o = json.loads(ln)
        except Exception:
            continue
        if isinstance(o, dict) and isinstance(o.get("seq"), int):
            objs.append(o)

    assert objs, "expected at least one parsable ops event"
    assert max(int(o["seq"]) for o in objs) == 101
