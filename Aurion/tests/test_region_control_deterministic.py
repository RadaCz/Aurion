from __future__ import annotations

import json
from pathlib import Path


def _write(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")


def test_region_control_is_deterministic(tmp_path: Path) -> None:
    from game.mvp.region_control_v1 import compute_region_control

    # Same semantic data, different ordering.
    villages_a = {
        "schema": "villages_v0",
        "villages": {
            "v2": {"owner_id": "bob", "x": 11, "y": 0},
            "v1": {"owner_id": "alice", "x": 1, "y": 0},
        },
    }
    villages_b = {
        "schema": "villages_v0",
        "villages": {
            "v1": {"owner_id": "alice", "x": 1, "y": 0},
            "v2": {"owner_id": "bob", "x": 11, "y": 0},
        },
    }
    alliances = {
        "schema": "alliances_v0",
        "alliances": {"ALP": {"tag": "ALP", "name": "Alpha", "leader_id": "alice", "members": ["alice", "bob"]}},
        "member_of": {"bob": "ALP", "alice": "ALP"},
    }

    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir()
    wd2.mkdir()
    _write(wd1 / "villages.json", villages_a)
    _write(wd2 / "villages.json", villages_b)
    _write(wd1 / "alliances.json", alliances)
    _write(wd2 / "alliances.json", alliances)

    r1 = compute_region_control(str(wd1), region_size=10)
    r2 = compute_region_control(str(wd2), region_size=10)

    assert r1 == r2
    assert r1.get("overall_winner", {}).get("tag") == "ALP"
