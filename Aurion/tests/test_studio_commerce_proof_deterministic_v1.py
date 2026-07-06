from __future__ import annotations

from pathlib import Path


def test_studio_commerce_proof_deterministic_v1(tmp_path: Path) -> None:
    """Studio commerce proof must be byte-identical across clean work_roots."""

    repo_root = Path(__file__).resolve().parents[1]
    from tools.studio_commerce_proof import export_studio_commerce_proof

    work_a = tmp_path / "work_a"
    work_b = tmp_path / "work_b"

    p_a = export_studio_commerce_proof(repo_root=repo_root, work_root=work_a, seed=1)
    p_b = export_studio_commerce_proof(repo_root=repo_root, work_root=work_b, seed=1)

    assert p_a.read_bytes() == p_b.read_bytes()
