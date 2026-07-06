from __future__ import annotations

from aurion_core.audit import proof_hash_event


def test_proof_hash_ignores_audit_only_fields():
    ev1 = {
        "t": "tick_done",
        "d": {"tick": 1, "outcome": {"x": 1}},
        "ts": "2026-01-10T12:00:00Z",
        "runtime_ms": 12.34,
        "host": "a",
        "pid": 123,
    }
    ev2 = dict(ev1)
    ev2["ts"] = "2026-01-10T12:00:01Z"
    ev2["runtime_ms"] = 99.9
    ev2["host"] = "b"
    ev2["pid"] = 999

    assert proof_hash_event(ev1) == proof_hash_event(ev2)
