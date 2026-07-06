from __future__ import annotations

import tempfile
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps


def test_player_belief_summary_is_deterministic_between_two_workdirs() -> None:
    from tools.player_belief_proof import generate_player_belief_summary

    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        w1 = Path(d1).resolve()
        w2 = Path(d2).resolve()
        (w1 / "reports").mkdir(parents=True, exist_ok=True)
        (w2 / "reports").mkdir(parents=True, exist_ok=True)

        seed = 12345
        p1 = generate_player_belief_summary(repo_root=Path(".").resolve(), work_root=w1, seed=seed)
        p2 = generate_player_belief_summary(repo_root=Path(".").resolve(), work_root=w2, seed=seed)

        b1 = p1.read_bytes()
        b2 = p2.read_bytes()
        assert b1 == b2
