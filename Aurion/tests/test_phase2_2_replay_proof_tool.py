from __future__ import annotations

from pathlib import Path

from tools.phase2_2_replay_proof import run_replay_proof


def test_phase2_2_replay_proof_missing_workdir() -> None:
    root = Path(__file__).resolve().parents[1]
    wd = root / "__nonexistent_workdir__"
    res = run_replay_proof(repo_root=root, workdir=wd, ticks=3, seed=1)
    assert res.get("ok") is False
    assert res.get("reason") == "missing_workdir"
