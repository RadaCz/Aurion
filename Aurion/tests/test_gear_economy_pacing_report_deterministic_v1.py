from __future__ import annotations

import json
from pathlib import Path


def test_gear_economy_pacing_report_deterministic_v1(tmp_path: Path) -> None:
    from tools.game_gear_economy_pacing_report import export_game_gear_economy_pacing_report

    repo_root = Path(__file__).resolve().parents[1]

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    w1.mkdir(parents=True, exist_ok=True)
    w2.mkdir(parents=True, exist_ok=True)

    export_game_gear_economy_pacing_report(repo_root=repo_root, work_root=w1, seed=1)
    export_game_gear_economy_pacing_report(repo_root=repo_root, work_root=w2, seed=1)

    p1 = w1 / "reports" / "game_gear_economy_pacing_report.json"
    p2 = w2 / "reports" / "game_gear_economy_pacing_report.json"

    b1 = p1.read_bytes()
    b2 = p2.read_bytes()
    assert b1 == b2

    obj = json.loads(p1.read_text(encoding="utf-8"))
    assert isinstance(obj, dict)
    assert str(obj.get("schema") or "") == "game_gear_economy_pacing_report_v1"
    assert obj.get("ok") is True
    assert obj.get("scenario_completed") is True
