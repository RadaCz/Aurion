from __future__ import annotations

from pathlib import Path


def test_game_export_endpoint_evidence_deterministic_v1(tmp_path: Path) -> None:
    """Evidence tool must be byte-identical across repeated runs on the same work_root."""

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    from tools.game_export_endpoint_evidence_export import export_game_export_endpoint_evidence

    p1 = export_game_export_endpoint_evidence(repo_root=repo_root, work_root=work_root)
    b1 = p1.read_bytes()
    p2 = export_game_export_endpoint_evidence(repo_root=repo_root, work_root=work_root)
    b2 = p2.read_bytes()

    assert b1 == b2
    assert (work_root / "exports" / "game_mvp_v1.zip").is_file()
