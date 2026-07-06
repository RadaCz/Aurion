from __future__ import annotations

import json
from pathlib import Path


def test_gear_economy_pacing_gate_passes_baseline_v1(tmp_path: Path) -> None:
    from tools.game_gear_economy_pacing_report import export_game_gear_economy_pacing_report

    repo_root = Path(__file__).resolve().parents[1]

    work_root = tmp_path / "w"
    work_root.mkdir(parents=True, exist_ok=True)

    export_game_gear_economy_pacing_report(repo_root=repo_root, work_root=work_root, seed=1)

    out = work_root / "reports" / "game_gear_economy_pacing_report.json"
    obj = json.loads(out.read_text(encoding="utf-8"))
    assert str(obj.get("schema") or "") == "game_gear_economy_pacing_report_v1"
    assert obj.get("scenario_completed") is True
    assert obj.get("ok") is True