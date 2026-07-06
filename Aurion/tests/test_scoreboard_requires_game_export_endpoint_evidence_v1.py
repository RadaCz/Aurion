from __future__ import annotations

from pathlib import Path


def test_scoreboard_requires_game_export_endpoint_evidence_v1(tmp_path: Path) -> None:
    """Scoreboard collectors must include Game Export Endpoint Evidence as a required report."""

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    from tools.scoreboard_verify import _run_collectors

    reports = _run_collectors(repo_root=repo_root, work_root=work_root, seed=1)

    assert ("reports/game_export_endpoint_evidence.json", "game_export_endpoint_evidence_v2") in reports
    assert (work_root / "reports" / "game_export_endpoint_evidence.json").is_file()
