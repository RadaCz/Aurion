from __future__ import annotations

from pathlib import Path

from tools.game_battle_replays_export import export_game_battle_replays


def test_game_battle_replays_payload_is_immutable_when_present(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    payload_p, report_p = export_game_battle_replays(repo_root=repo_root, work_root=work_root, seed=1)
    b_payload1 = payload_p.read_bytes()
    b_report1 = report_p.read_bytes()

    payload_p2, report_p2 = export_game_battle_replays(repo_root=repo_root, work_root=work_root, seed=1)
    assert payload_p2 == payload_p
    assert report_p2 == report_p
    b_payload2 = payload_p2.read_bytes()
    b_report2 = report_p2.read_bytes()

    assert b_payload2 == b_payload1
    assert b_report2 == b_report1
