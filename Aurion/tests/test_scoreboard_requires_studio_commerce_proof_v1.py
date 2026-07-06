from __future__ import annotations

from pathlib import Path


def test_scoreboard_requires_studio_commerce_proof_v1(tmp_path: Path) -> None:
    """Scoreboard collectors must include Studio Commerce Proof as a required report."""

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    from tools.scoreboard_verify import _run_collectors

    reports = _run_collectors(repo_root=repo_root, work_root=work_root, seed=1)

    assert ("reports/studio_commerce_proof.json", "studio_commerce_proof_v1") in reports
    assert (work_root / "reports" / "studio_commerce_proof.json").is_file()