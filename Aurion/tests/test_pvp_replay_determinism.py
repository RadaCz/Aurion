from __future__ import annotations
import pytest

pytestmark = [pytest.mark.determinism]

import hashlib
import json

from game.pvp.replay_v0 import generate_replay

def _hash(obj) -> str:
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(s).hexdigest()

def test_pvp_replay_determinism_same_seed_same_input():
    attack_event = {
        "id": "event_123",
        "battle_id": "battle_event_123",
        "tick_resolved": 42,
        "result": {
            "inputs": {"from": "v1", "to": "v2", "attacker_id": "p1"},
            "rounds": [{"r": 1, "a": 1}],
            "outcome": {"winner": "attacker", "loot": {"wood": 1}},
        },
    }
    seed = "seed_abc"
    r1 = generate_replay(attack_event, seed)
    r2 = generate_replay(attack_event, seed)
    assert _hash(r1) == _hash(r2)

def test_pvp_replay_determinism_different_seed_changes_replay():
    attack_event = {
        "id": "event_123",
        "battle_id": "battle_event_123",
        "tick_resolved": 42,
        "result": {
            "inputs": {"from": "v1", "to": "v2", "attacker_id": "p1"},
            "rounds": [{"r": 1, "a": 1}],
            "outcome": {"winner": "attacker", "loot": {"wood": 1}},
        },
    }
    r1 = generate_replay(attack_event, "seed_abc")
    r2 = generate_replay(attack_event, "seed_xyz")
    assert _hash(r1) != _hash(r2)
