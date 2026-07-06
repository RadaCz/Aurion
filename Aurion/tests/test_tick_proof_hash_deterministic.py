from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from game.mvp.tick_runner import init_workdir, run_tick

def _proof_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def test_three_runs_same_tick_same_proof_hash(tmp_path):
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    hashes = []
    for i in range(3):
        wd = tmp_path / f"wd_{i}"
        init_workdir(str(wd), seed=1, season_length_ticks=30)

        # same deterministic commands at tick 0
        cmd_path = wd / "commands.jsonl"
        cmds = [
            {"schema": "command_v0", "id": "c1", "tick": 0, "player_id": "p1", "type": "FOUND_VILLAGE", "payload": {"name": "Alpha"}},
            {"schema": "command_v0", "id": "c2", "tick": 0, "player_id": "p2", "type": "FOUND_VILLAGE", "payload": {"name": "Beta"}},
        ]
        with open(cmd_path, "a", encoding="utf-8") as f:
            for c in cmds:
                f.write(json.dumps(c, sort_keys=True) + "\n")

        _ = run_tick(str(wd), contract_path=contract)

        proof_path = wd / "runs" / "tick_000000" / "proof.json"
        assert proof_path.exists()
        hashes.append(_proof_sha256(proof_path))

    assert hashes[0] == hashes[1] == hashes[2]
