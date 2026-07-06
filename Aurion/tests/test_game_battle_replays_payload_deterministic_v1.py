import json
from pathlib import Path

from tools.game_battle_replays_export import export_game_battle_replays


def test_game_battle_replays_payload_deterministic_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    # First run.
    export_game_battle_replays(repo_root=repo_root, work_root=work_root, seed=1)
    report_p = work_root / "reports" / "game_battle_replays.json"
    payload_p = work_root / "game" / "out" / "artifacts" / "battle_replays.json"
    b_report_1 = report_p.read_bytes()
    b_payload_1 = payload_p.read_bytes()

    # Second run on the same work_root.
    export_game_battle_replays(repo_root=repo_root, work_root=work_root, seed=1)
    b_report_2 = report_p.read_bytes()
    b_payload_2 = payload_p.read_bytes()

    assert b_report_1 == b_report_2
    assert b_payload_1 == b_payload_2

    # Canonical payload: must parse and have stable sorted ids.
    payload_obj = json.loads(b_payload_1.decode("utf-8"))
    ids = payload_obj.get("replay_ids")
    assert isinstance(ids, list)
    assert ids == sorted(ids)
