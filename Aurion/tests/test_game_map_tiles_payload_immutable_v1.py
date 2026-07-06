from __future__ import annotations

from pathlib import Path

from tools.game_map_tiles_export import export_game_map_tiles


def test_game_map_tiles_payload_is_immutable_when_present(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    _, report_p1 = export_game_map_tiles(repo_root=repo_root, work_root=work_root, seed=1)
    payload_p = work_root / "game" / "out" / "artifacts" / "map_tiles.json"
    b1 = payload_p.read_bytes()
    r1 = report_p1.read_bytes()

    _, report_p2 = export_game_map_tiles(repo_root=repo_root, work_root=work_root, seed=1)
    b2 = payload_p.read_bytes()
    r2 = report_p2.read_bytes()

    assert b1 == b2
    assert r1 == r2