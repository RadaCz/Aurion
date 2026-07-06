from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tools.funnel_metrics_v1 import write_funnel_metrics


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_funnel_metrics_progress_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "contract.json").write_text(json.dumps({"schema": "test"}, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "P", "village_name": "V", "x": 1, "y": 1},
        client_request_id="t_register",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Deterministically add one build report to satisfy build step.
    reports = wd / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "build_test.json").write_text(
        json.dumps({"schema": "build_report_v1", "tick": 1}, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    out = write_funnel_metrics(str(wd))
    doc = _load_json(out)
    assert doc.get("schema") == "funnel_metrics_v1"
    funnel = doc.get("funnel")
    assert isinstance(funnel, dict)
    assert bool((funnel.get("start") or {}).get("ok")) is True
    assert bool((funnel.get("build") or {}).get("ok")) is True
