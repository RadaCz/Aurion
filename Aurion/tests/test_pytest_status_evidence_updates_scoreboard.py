from __future__ import annotations

import json
from pathlib import Path

from aurion.ops.progress_proof_v1 import attach_objectives_v1
from aurion.ops.scoreboard_v1 import compute_scoreboard
from tools.pytest_evidence_export import export_pytest_evidence


def test_pytest_status_evidence_updates_scoreboard(tmp_path: Path) -> None:
    work_root = tmp_path / "wr"
    (work_root / ".aurion" / "status").mkdir(parents=True)

    # Simulate last pytest run status produced by tooling.
    status = {
        "schema": "pytest_evidence_v2",
        "collected": 10,
        "passed": 10,
        "failed": 0,
        "skipped": 0,
        "errors": 0,
    }
    (work_root / ".aurion" / "status" / "pytest_evidence.json").write_text(
        json.dumps(status, sort_keys=True, indent=2), encoding="utf-8"
    )

    # Export evidence report.
    export_pytest_evidence(work_root=work_root)

    # Scoreboard must reflect evidence via objectives.
    repo_root = Path(__file__).resolve().parents[1]
    queue_root = work_root / ".aurion" / "queue"
    queue_root.mkdir(parents=True)
    sb = compute_scoreboard(repo_root=repo_root, work_root=work_root, queue_root=queue_root)
    sb2 = attach_objectives_v1(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        test_results={},
        scoreboard=sb,
    )

    objectives = sb2.get("objectives")
    assert isinstance(objectives, dict)
    assert objectives.get("pytest_all_passed") is True
    assert int(objectives.get("pytest_pass_rate_bps") or 0) == 10000
