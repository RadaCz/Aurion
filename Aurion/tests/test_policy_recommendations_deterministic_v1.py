import json
from pathlib import Path

import pytest


@pytest.mark.t0
def test_policy_recommendations_is_deterministic_for_same_events(tmp_path: Path) -> None:
    from tools.policy_recommendations import export_policy_recommendations

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    w1.mkdir(parents=True, exist_ok=True)
    w2.mkdir(parents=True, exist_ok=True)

    ev = """{\"schema\":\"ops_event_v1\",\"seq\":1,\"type\":\"ORDER_CREATED\",\"order_id\":\"o1\",\"stage\":\"CREATED\"}\n"""
    (w1 / "events.jsonl").write_text(ev, encoding="utf-8")
    (w2 / "events.jsonl").write_text(ev, encoding="utf-8")

    p1 = export_policy_recommendations(work_root=w1)
    p2 = export_policy_recommendations(work_root=w2)

    d1 = json.loads(p1.read_text(encoding="utf-8"))
    d2 = json.loads(p2.read_text(encoding="utf-8"))
    assert d1 == d2
