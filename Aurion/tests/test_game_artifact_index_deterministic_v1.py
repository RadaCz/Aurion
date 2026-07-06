from __future__ import annotations

from pathlib import Path

from tools.game_artifact_index_export import export_game_artifact_index


def test_game_artifact_index_deterministic_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    # Run twice on the same work_root; report + index must be byte-identical.
    export_game_artifact_index(repo_root=repo_root, work_root=work_root, seed=1)
    b1_report = (work_root / "reports" / "game_artifact_index.json").read_bytes()
    b1_index = (work_root / "game" / "out" / "game_index.json").read_bytes()

    export_game_artifact_index(repo_root=repo_root, work_root=work_root, seed=1)
    b2_report = (work_root / "reports" / "game_artifact_index.json").read_bytes()
    b2_index = (work_root / "game" / "out" / "game_index.json").read_bytes()

    assert b1_report == b2_report
    assert b1_index == b2_index
