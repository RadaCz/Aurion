from __future__ import annotations

from pathlib import Path


def test_studio_commerce_proof_idempotent_on_existing_work_root_v1(tmp_path: Path) -> None:
    """Regression: proof must be byte-identical on repeated runs over same work_root.

    This guards the scoreboard determinism contract:
      collector report == PURE FUNCTION(work_root, seed)
    """

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"
    (work_root / ".aurion" / "status").mkdir(parents=True)

    from tools.studio_commerce_proof import export_studio_commerce_proof

    p1 = export_studio_commerce_proof(repo_root=repo_root, work_root=work_root, seed=1)
    b1 = p1.read_bytes()

    p2 = export_studio_commerce_proof(repo_root=repo_root, work_root=work_root, seed=1)
    b2 = p2.read_bytes()

    assert p1 == p2
    assert b1 == b2
