from __future__ import annotations

from pathlib import Path


def test_game_export_e2e_proof_deterministic_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]

    from tools.game_export_e2e_proof import export_game_export_e2e_proof

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"

    p1 = export_game_export_e2e_proof(repo_root=repo_root, work_root=w1, seed=1)
    p2 = export_game_export_e2e_proof(repo_root=repo_root, work_root=w2, seed=1)

    b1 = p1.read_bytes()
    b2 = p2.read_bytes()

    assert b1 == b2
