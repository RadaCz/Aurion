from __future__ import annotations

import tempfile
from pathlib import Path


def test_game_pressure_loop_proof_is_deterministic_across_workdirs() -> None:
    """The pressure-loop proof report must be byte-identical across two work roots.

    Determinism scope: same repo_root + same seed -> identical canonical report bytes.
    """

    from tools.game_loop_10min_proof import generate_game_loop_10min_proof

    repo_root = Path(__file__).resolve().parents[1]

    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        w1 = Path(d1).resolve()
        w2 = Path(d2).resolve()

        p1 = generate_game_loop_10min_proof(repo_root=repo_root, work_root=w1, seed=1)
        p2 = generate_game_loop_10min_proof(repo_root=repo_root, work_root=w2, seed=1)

        assert p1.read_bytes() == p2.read_bytes()
