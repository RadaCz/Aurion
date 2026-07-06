from __future__ import annotations

from pathlib import Path


def test_game_mvp_smoke_proof_deterministic_v1(tmp_path: Path) -> None:
    """Game MVP smoke proof must be byte-identical across repeated runs."""

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    from tools.game_mvp_smoke_proof import export_game_mvp_smoke_proof

    p1 = export_game_mvp_smoke_proof(repo_root=repo_root, work_root=work_root, seed=1)
    b1 = p1.read_bytes()

    p2 = export_game_mvp_smoke_proof(repo_root=repo_root, work_root=work_root, seed=1)
    b2 = p2.read_bytes()

    assert b1 == b2
