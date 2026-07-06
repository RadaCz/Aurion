from __future__ import annotations

from game.mvp.intel import decay_intel, filter_intel_payload


def test_intel_decay_deterministic() -> None:
    rep = {"tick": 0, "data": {"x": 1}}
    a = decay_intel(rep, tick=10, decay_ticks=5)
    b = decay_intel(rep, tick=10, decay_ticks=5)
    assert a == b
    assert a["stale"] is True


def test_no_poi_leak_extended() -> None:
    payload = {"x": 0, "y": 0, "poi": {"type": "dungeon"}}
    filtered = filter_intel_payload(payload, allow_poi=False)
    assert filtered.get("poi") is None
