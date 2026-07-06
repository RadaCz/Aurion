from __future__ import annotations

from pathlib import Path


def test_game_world_snapshot_deterministic_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    w1.mkdir(parents=True)
    w2.mkdir(parents=True)

    from tools.game_world_snapshot_export import export_game_world_snapshot

    export_game_world_snapshot(repo_root=repo_root, work_root=w1, seed=1, ticks=5)
    export_game_world_snapshot(repo_root=repo_root, work_root=w2, seed=1, ticks=5)

    r1 = (w1 / "reports" / "game_world_snapshot.json").read_bytes()
    r2 = (w2 / "reports" / "game_world_snapshot.json").read_bytes()
    assert r1 == r2

    s1 = (w1 / "game" / "out" / "game_world_snapshot.json").read_bytes()
    s2 = (w2 / "game" / "out" / "game_world_snapshot.json").read_bytes()
    assert s1 == s2
